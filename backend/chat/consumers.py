import json
from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.middleware import BaseMiddleware
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.cache import cache
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.tokens import AccessToken

from .models import Message, Room

User = get_user_model()
PRESENCE_TTL_SECONDS = 60


def _presence_key(user_id: int) -> str:
    return f"presence:user:{user_id}"


def mark_user_online(user_id: int, ttl: int = PRESENCE_TTL_SECONDS) -> None:
    cache.set(_presence_key(user_id), True, timeout=ttl)


def mark_user_offline(user_id: int) -> None:
    cache.delete(_presence_key(user_id))


def get_online_user_ids(user_ids: list[int]) -> set[int]:
    if not user_ids:
        return set()
    keys = {_presence_key(uid): uid for uid in set(user_ids)}
    found = cache.get_many(list(keys.keys()))
    return {keys[k] for k, v in found.items() if v}


@database_sync_to_async
def get_user_from_token(token_str):
    try:
        token = AccessToken(token_str)
        user_id = token.get("user_id")
        if not user_id:
            return AnonymousUser()
        return User.objects.filter(id=user_id).first() or AnonymousUser()
    except (InvalidToken, TokenError, Exception):
        return AnonymousUser()


class JwtAuthMiddleware(BaseMiddleware):
    async def __call__(self, scope, receive, send):
        query_string = scope.get("query_string", b"").decode("utf-8")
        params = parse_qs(query_string)
        token_list = params.get("token", [])

        if token_list:
            scope["user"] = await get_user_from_token(token_list[0])
        else:
            scope["user"] = AnonymousUser()

        return await super().__call__(scope, receive, send)


class ChatConsumer(AsyncWebsocketConsumer):
    @database_sync_to_async
    def user_can_access_room(self, user_id, room_id):
        return Room.objects.filter(id=room_id, participants__id=user_id).exists()

    @database_sync_to_async
    def get_related_user_ids(self, user_id: int) -> list[int]:
        partner_ids = (
            Room.objects.filter(participants__id=user_id)
            .exclude(participants__id=user_id)
            .values_list("participants__id", flat=True)
        )
        return list(set(partner_ids))

    @database_sync_to_async
    def save_message(self, user_id, room_id, content):
        room = Room.objects.get(id=room_id)
        sender = User.objects.get(id=user_id)
        msg = Message.objects.create(room=room, sender=sender, content=content)
        return {
            "id": msg.id,
            "room": msg.room_id,
            "sender": {
                "id": sender.id,
                "username": sender.username,
            },
            "content": msg.content,
            "created_at": msg.created_at.isoformat(),
        }

    async def broadcast_presence(self, user_id: int, is_online: bool):
        target_ids = await self.get_related_user_ids(user_id)
        for target_id in target_ids:
            await self.channel_layer.group_send(
                f"user_{target_id}",
                {
                    "type": "presence.update",
                    "user_id": user_id,
                    "is_online": is_online,
                },
            )

    async def connect(self):
        user = self.scope.get("user")
        if not user or not user.is_authenticated:
            await self.close(code=4001)
            return

        self.room_id = self.scope["url_route"]["kwargs"]["room_id"]
        can_access = await self.user_can_access_room(user.id, self.room_id)
        if not can_access:
            await self.close(code=4003)
            return

        self.room_group_name = f"chat_{self.room_id}"
        self.user_group_name = f"user_{user.id}"

        await self.channel_layer.group_add(self.room_group_name, self.channel_name)
        await self.channel_layer.group_add(self.user_group_name, self.channel_name)
        await self.accept()

        await database_sync_to_async(mark_user_online)(user.id)
        await self.broadcast_presence(user.id, True)

    async def disconnect(self, close_code):
        if hasattr(self, "room_group_name"):
            await self.channel_layer.group_discard(
                self.room_group_name,
                self.channel_name,
            )

        user = self.scope.get("user")
        if hasattr(self, "user_group_name"):
            await self.channel_layer.group_discard(
                self.user_group_name,
                self.channel_name,
            )

        if user and user.is_authenticated:
            await database_sync_to_async(mark_user_offline)(user.id)
            await self.broadcast_presence(user.id, False)

    async def receive(self, text_data=None, bytes_data=None):
        user = self.scope.get("user")
        if not user or not user.is_authenticated:
            await self.close(code=4001)
            return

        if not text_data:
            return

        try:
            data = json.loads(text_data)
        except json.JSONDecodeError:
            return

        event_type = data.get("type", "message")

        if event_type == "ping":
            await database_sync_to_async(mark_user_online)(user.id)
            return

        if event_type == "typing":
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    "type": "chat.typing",
                    "user_id": user.id,
                    "username": user.username,
                    "is_typing": bool(data.get("is_typing", False)),
                },
            )
            return

        content = (data.get("content") or "").strip()
        if not content:
            return

        payload = await self.save_message(user.id, self.room_id, content)

        await self.channel_layer.group_send(
            self.room_group_name,
            {
                "type": "chat.message",
                "message": payload,
            },
        )

    async def presence_update(self, event):
        await self.send(
            text_data=json.dumps(
                {
                    "type": "presence",
                    "user_id": event["user_id"],
                    "is_online": event["is_online"],
                }
            )
        )

    async def chat_typing(self, event):
        current_user = self.scope.get("user")
        if current_user and event["user_id"] == current_user.id:
            return

        await self.send(
            text_data=json.dumps(
                {
                    "type": "typing",
                    "user_id": event["user_id"],
                    "username": event["username"],
                    "is_typing": event["is_typing"],
                }
            )
        )

    async def chat_message(self, event):
        await self.send(text_data=json.dumps(event["message"]))