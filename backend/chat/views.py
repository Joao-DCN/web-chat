from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Message, Room, RoomReadState
from .serializers import MessageSerializer, RoomSerializer


class RoomMarkReadView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, room_id):
        room = get_object_or_404(Room, id=room_id)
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
        return Room.objects.all().prefetch_related("participants").order_by("-created_at")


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
        room.participants.add(request.user)
        serializer = RoomSerializer(room, context={"request": request})
        return Response(serializer.data, status=status.HTTP_200_OK)