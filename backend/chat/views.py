from django.contrib.auth import get_user_model
from django.db.models import Count, Max, Q
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .consumers import get_online_user_ids
from .models import Contact, Message, Room, RoomReadState
from .serializers import (
    ContactSerializer,
    MessageSerializer,
    RegisterSerializer,
    RoomSerializer,
    UserSummarySerializer,
)

User = get_user_model()


class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]


class MeView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        serializer = UserSummarySerializer(request.user)
        return Response(serializer.data, status=status.HTTP_200_OK)


class ContactListCreateView(generics.ListCreateAPIView):
    serializer_class = ContactSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return (
            Contact.objects.filter(owner=self.request.user)
            .select_related("contact")
            .order_by("alias")
        )


class ContactDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self, request, contact_id):
        return get_object_or_404(
            Contact,
            owner=request.user,
            contact_id=contact_id,
        )

    def patch(self, request, contact_id):
        contact_obj = self.get_object(request, contact_id)
        serializer = ContactSerializer(
            contact_obj,
            data=request.data,
            partial=True,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, contact_id):
        contact_obj = self.get_object(request, contact_id)
        contact_obj.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class DirectRoomCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        target_user_id = request.data.get("user_id")
        if not target_user_id:
            return Response(
                {"detail": "Informe o campo user_id."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            target_user_id = int(target_user_id)
        except (TypeError, ValueError):
            return Response(
                {"detail": "user_id inválido."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if target_user_id == request.user.id:
            return Response(
                {"detail": "Não é possível criar uma sala particular consigo mesmo."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        target_user = get_object_or_404(User, pk=target_user_id)

        existing_room = (
            Room.objects.filter(is_direct=True, participants=request.user)
            .filter(participants=target_user)
            .annotate(participant_total=Count("participants"))
            .filter(participant_total=2)
            .prefetch_related("participants")
            .first()
        )

        if existing_room:
            serializer = RoomSerializer(existing_room, context={"request": request})
            return Response(serializer.data, status=status.HTTP_200_OK)

        room = Room.objects.create(
            name=f"DM: {request.user.username} & {target_user.username}",
            is_direct=True,
        )
        room.participants.add(request.user, target_user)

        serializer = RoomSerializer(room, context={"request": request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class RoomMarkReadView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, room_id):
        room = get_object_or_404(Room, id=room_id, participants=request.user)
        RoomReadState.objects.update_or_create(
            room=room,
            user=request.user,
            defaults={"last_read_at": timezone.now()},
        )
        return Response({"status": "ok"}, status=status.HTTP_200_OK)


class RoomListCreateView(generics.ListCreateAPIView):
    serializer_class = RoomSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return (
            Room.objects.filter(participants=self.request.user)
            .distinct()
            .annotate(
                last_activity_at=Coalesce(Max("messages__created_at"), "created_at")
            )
            .prefetch_related("participants")
            .order_by("-last_activity_at", "-created_at")
        )


class RoomMessageListView(generics.ListAPIView):
    serializer_class = MessageSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        room = get_object_or_404(
            Room,
            pk=self.kwargs["room_id"],
            participants=self.request.user,
        )
        return Message.objects.filter(room=room).select_related("sender")


class RoomJoinView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, room_id):
        room = get_object_or_404(Room, pk=room_id)
        if room.is_direct and not room.participants.filter(pk=request.user.pk).exists():
            return Response(
                {"detail": "Você não pode entrar em uma sala particular."},
                status=status.HTTP_403_FORBIDDEN,
            )
        room.participants.add(request.user)
        serializer = RoomSerializer(room, context={"request": request})
        return Response(serializer.data, status=status.HTTP_200_OK)


class PresenceStatusView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        raw_ids = request.query_params.get("ids", "")
        user_ids = []

        for part in raw_ids.split(","):
            part = part.strip()
            if not part:
                continue
            try:
                uid = int(part)
                if uid > 0:
                    user_ids.append(uid)
            except ValueError:
                continue

        if not user_ids:
            return Response({"online_user_ids": []}, status=status.HTTP_200_OK)

        online_ids = sorted(get_online_user_ids(user_ids))
        return Response({"online_user_ids": online_ids}, status=status.HTTP_200_OK)