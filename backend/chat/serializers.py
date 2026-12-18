from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import Contact, Message, Room, RoomReadState

User = get_user_model()


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=6)
    password_confirm = serializers.CharField(write_only=True, min_length=6)

    class Meta:
        model = User
        fields = ("id", "username", "password", "password_confirm")

    def validate_username(self, value):
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("O nome de usuário não pode ficar vazio.")
        if User.objects.filter(username__iexact=cleaned).exists():
            raise serializers.ValidationError("Este nome de usuário já está em uso.")
        return cleaned

    def validate(self, attrs):
        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError({"password_confirm": "As senhas não coincidem."})
        return attrs

    def create(self, validated_data):
        validated_data.pop("password_confirm")
        username = validated_data["username"].strip()
        user = User.objects.create_user(
            username=username,
            password=validated_data["password"],
        )
        return user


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
    other_user = serializers.SerializerMethodField()
    last_activity_at = serializers.SerializerMethodField()

    class Meta:
        model = Room
        fields = [
            "id",
            "name",
            "is_direct",
            "participants",
            "participant_ids",
            "other_user",
            "created_at",
            "last_activity_at",
            "has_unread",
        ]
        read_only_fields = [
            "id",
            "is_direct",
            "other_user",
            "created_at",
            "last_activity_at",
            "has_unread",
        ]

    def get_last_activity_at(self, obj):
        annotated = getattr(obj, "last_activity_at", None)
        if annotated:
            return annotated.isoformat()
        last_msg = obj.messages.order_by("-created_at").first()
        dt = last_msg.created_at if last_msg else obj.created_at
        return dt.isoformat()

    def _get_other_user(self, instance):
        request = self.context.get("request")
        if not instance.is_direct or not request or not request.user.is_authenticated:
            return None
        return instance.participants.exclude(pk=request.user.pk).first()

    def get_other_user(self, obj):
        other_user = self._get_other_user(obj)
        if not other_user:
            return None
        return UserSummarySerializer(other_user).data

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        other_user = self._get_other_user(instance)

        if other_user and request and request.user.is_authenticated:
            saved_contact = Contact.objects.filter(
                owner=request.user,
                contact=other_user,
            ).first()
            if saved_contact:
                data["name"] = saved_contact.alias
            else:
                data["name"] = f"{other_user.username} (ID #{other_user.id})"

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