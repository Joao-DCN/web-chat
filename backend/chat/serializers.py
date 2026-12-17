from django.contrib.auth import get_user_model
from rest_framework import serializers
from .models import Message, Room, RoomReadState

User = get_user_model()


class UserSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username"]


class MessageSerializer(serializers.ModelSerializer):
    sender = UserSummarySerializer(read_only=True)

    class Meta:
        model = Message
        fields = ["id", "room", "sender", "content", "created_at"]
        read_only_fields = ["id", "room", "sender", "created_at"]


class RoomSerializer(serializers.ModelSerializer):
    participants = UserSummarySerializer(many=True, read_only=True)
    participant_ids = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(),
        many=True,
        write_only=True,
        required=False,
        source="participants",
    )
    has_unread = serializers.SerializerMethodField()

    class Meta:
        model = Room
        fields = [
            "id",
            "name",
            "participants",
            "participant_ids",
            "created_at",
            "has_unread",
        ]
        read_only_fields = ["id", "created_at", "has_unread"]

    def get_has_unread(self, obj):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return False

        other_messages = obj.messages.exclude(sender=request.user)
        if not other_messages.exists():
            return False

        read_state = RoomReadState.objects.filter(
            room=obj,
            user=request.user,
        ).first()

        if not read_state:
            return True

        return other_messages.filter(created_at__gt=read_state.last_read_at).exists()

    def create(self, validated_data):
        request = self.context["request"]
        participants = validated_data.pop("participants", [])
        room = Room.objects.create(**validated_data)
        room.participants.add(request.user, *participants)
        return room