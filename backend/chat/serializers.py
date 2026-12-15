from django.contrib.auth import get_user_model
from rest_framework import serializers
from .models import Message, Room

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

    class Meta:
        model = Room
        fields = ["id", "name", "participants", "participant_ids", "created_at"]
        read_only_fields = ["id", "created_at"]

    def create(self, validated_data):
        request = self.context["request"]
        participants = validated_data.pop("participants", [])
        room = Room.objects.create(**validated_data)
        room.participants.add(request.user, *participants)
        return room