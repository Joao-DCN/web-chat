from django.urls import path
from .views import RoomJoinView, RoomListCreateView, RoomMessageListView

urlpatterns = [
    path("rooms/", RoomListCreateView.as_view(), name="room-list-create"),
    path("rooms/<int:room_id>/join/", RoomJoinView.as_view(), name="room-join"),
    path(
        "rooms/<int:room_id>/messages/",
        RoomMessageListView.as_view(),
        name="room-messages",
    ),
]