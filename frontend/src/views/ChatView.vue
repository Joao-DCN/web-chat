<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import api, { getWsUrl } from "../services/api";

const router = useRouter();
const currentUser = ref(localStorage.getItem("username") || "");
const rooms = ref([]);
const activeRoom = ref(null);
const messages = ref([]);
const newRoomName = ref("");
const newMessage = ref("");
const wsStatus = ref("desconectado");
const messagesBox = ref(null);

let socket = null;

async function scrollToBottom() {
  await nextTick();
  if (messagesBox.value) {
    messagesBox.value.scrollTop = messagesBox.value.scrollHeight;
  }
}

function closeSocket() {
  if (socket) {
    socket.onclose = null;
    socket.close();
    socket = null;
  }
  wsStatus.value = "desconectado";
}

async function fetchRooms() {
  const { data } = await api.get("/chat/rooms/");
  rooms.value = data;
}

async function createRoom() {
  const name = newRoomName.value.trim();
  if (!name) return;
  const { data } = await api.post("/chat/rooms/", { name });
  rooms.value.unshift(data);
  newRoomName.value = "";
  await selectRoom(data);
}

function connectWebSocket(roomId) {
  closeSocket();
  wsStatus.value = "conectando...";
  socket = new WebSocket(getWsUrl(roomId));

  socket.onopen = () => {
    wsStatus.value = "conectado";
  };

  socket.onmessage = async (event) => {
    const payload = JSON.parse(event.data);
    messages.value.push(payload);
    await scrollToBottom();
  };

  socket.onclose = () => {
    wsStatus.value = "desconectado";
  };
}

async function selectRoom(room) {
  activeRoom.value = room;
  messages.value = [];
  const { data } = await api.get(`/chat/rooms/${room.id}/messages/`);
  messages.value = data;
  await scrollToBottom();
  connectWebSocket(room.id);
}

function sendMessage() {
  const text = newMessage.value.trim();
  if (!text || !socket || socket.readyState !== WebSocket.OPEN) return;
  socket.send(JSON.stringify({ content: text }));
  newMessage.value = "";
}

function logout() {
  closeSocket();
  localStorage.removeItem("access_token");
  localStorage.removeItem("refresh_token");
  localStorage.removeItem("username");
  router.push("/login");
}

onMounted(async () => {
  await fetchRooms();
  if (rooms.value.length > 0) {
    await selectRoom(rooms.value[0]);
  }
});

onBeforeUnmount(() => {
  closeSocket();
});
</script>

<template>
  <div style="display: flex; height: 100vh; font-family: sans-serif;">
    <aside style="width: 280px; border-right: 1px solid #ddd; padding: 1rem; display: flex; flex-direction: column; gap: 1rem;">
      <div style="display: flex; justify-content: space-between; align-items: center;">
        <strong>{{ currentUser }}</strong>
        <button @click="logout" style="cursor: pointer;">Sair</button>
      </div>

      <form @submit.prevent="createRoom" style="display: flex; gap: 0.4rem;">
        <input
          v-model="newRoomName"
          type="text"
          placeholder="Nova sala..."
          style="flex: 1; padding: 0.45rem;"
        />
        <button type="submit" style="padding: 0.45rem 0.7rem; cursor: pointer;">+</button>
      </form>

      <div style="display: flex; flex-direction: column; gap: 0.35rem; overflow-y: auto;">
        <button
          v-for="room in rooms"
          :key="room.id"
          @click="selectRoom(room)"
          :style="{
            textAlign: 'left',
            padding: '0.6rem',
            cursor: 'pointer',
            background: activeRoom?.id === room.id ? '#e3f2fd' : '#f7f7f7',
            border: '1px solid #ddd',
          }"
        >
          {{ room.name }}
        </button>
      </div>
    </aside>

    <section style="flex: 1; display: flex; flex-direction: column; padding: 1rem;">
      <template v-if="activeRoom">
        <header style="border-bottom: 1px solid #ddd; padding-bottom: 0.6rem; display: flex; justify-content: space-between;">
          <h2 style="margin: 0;">{{ activeRoom.name }}</h2>
          <small>WS: {{ wsStatus }}</small>
        </header>

        <div
          ref="messagesBox"
          style="flex: 1; overflow-y: auto; padding: 1rem 0; display: flex; flex-direction: column; gap: 0.6rem;"
        >
          <div
            v-for="msg in messages"
            :key="msg.id"
            style="padding: 0.5rem 0.75rem; border-radius: 6px; background: #f1f3f5; max-width: 70%;"
          >
            <strong>{{ msg.sender?.username }}</strong>: {{ msg.content }}
          </div>
        </div>

        <form @submit.prevent="sendMessage" style="display: flex; gap: 0.5rem; border-top: 1px solid #ddd; padding-top: 0.75rem;">
          <input
            v-model="newMessage"
            type="text"
            placeholder="Digite uma mensagem..."
            style="flex: 1; padding: 0.6rem;"
          />
          <button type="submit" style="padding: 0.6rem 1rem; cursor: pointer;">Enviar</button>
        </form>
      </template>

      <div v-else style="margin: auto; color: #666;">
        Crie ou selecione uma sala para começar a conversar.
      </div>
    </section>
  </div>
</template>