from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import Contact, Message, Room, RoomReadState

User = get_user_model()


class UserSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username"]


class ContactSerializer(serializers.ModelSerializer):
    contact_id = serializers.IntegerField(write_only=True)
    contact = UserSummarySerializer(read_only=True)

    class Meta:
        model = Contact
        fields = ["id", "contact", "contact_id", "alias", "created_at"]
        read_only_fields = ["id", "contact", "created_at"]

    def validate_contact_id(self, value):
        request = self.context["request"]
        if value == request.user.id:
            raise serializers.ValidationError("Você não pode adicionar a si mesmo como contato.")
        if not User.objects.filter(pk=value).exists():
            raise serializers.ValidationError("Usuário não encontrado.")
        return value

    def validate(self, attrs):
        request = self.context["request"]
        contact_id = attrs.get("contact_id")
        if self.instance is None and contact_id is not None:
            if Contact.objects.filter(owner=request.user, contact_id=contact_id).exists():
                raise serializers.ValidationError(
                    {"contact_id": "Este usuário já está na sua lista de contatos."}
                )
        return attrs

    def create(self, validated_data):
        request = self.context["request"]
        contact_id = validated_data.pop("contact_id")
        target_user = User.objects.get(pk=contact_id)
        return Contact.objects.create(
            owner=request.user,
            contact=target_user,
            **validated_data,
        )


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
            "is_direct",
            "participants",
            "participant_ids",
            "created_at",
            "has_unread",
        ]
        read_only_fields = ["id", "is_direct", "created_at", "has_unread"]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")

        if instance.is_direct and request and request.user.is_authenticated:
            other_user = (
                instance.participants.exclude(pk=request.user.pk).first()
            )
            if other_user:
                saved_contact = Contact.objects.filter(
                    owner=request.user,
                    contact=other_user,
                ).first()
                data["name"] = saved_contact.alias if saved_contact else other_user.username

        return data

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