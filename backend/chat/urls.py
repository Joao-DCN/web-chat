from django.urls import path

from .views import (
    ContactDetailView,
    ContactListCreateView,
    DirectRoomCreateView,
    MeView,
    PresenceStatusView,
    RegisterView,
    RoomJoinView,
    RoomListCreateView,
    RoomMarkReadView,
    RoomMessageListView,
)

urlpatterns = [
    path("me/", MeView.as_view(), name="chat-me"),
    path("auth/register/", RegisterView.as_view(), name="auth-register"),
    path("contacts/", ContactListCreateView.as_view(), name="contact-list-create"),
    path("contacts/<int:contact_id>/", ContactDetailView.as_view(), name="contact-detail"),
    path("presence/", PresenceStatusView.as_view(), name="chat-presence"),
    path("rooms/", RoomListCreateView.as_view(), name="room-list-create"),
    path("rooms/direct/", DirectRoomCreateView.as_view(), name="room-direct-create"),
    path("rooms/<int:room_id>/join/", RoomJoinView.as_view(), name="room-join"),
    path("rooms/<int:room_id>/read/", RoomMarkReadView.as_view(), name="room-mark-read"),
    path("rooms/<int:room_id>/messages/", RoomMessageListView.as_view(), name="room-messages"),
]