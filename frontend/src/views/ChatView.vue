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
const joinRoomId = ref("");
const joinError = ref("");
const newMessage = ref("");
const wsStatus = ref("desconectado");
const messagesBox = ref(null);

let socket = null;
let reconnectTimer = null;
let reconnectAttempts = 0;
let manualClose = false;

async function scrollToBottom() {
  await nextTick();
  if (messagesBox.value) {
    messagesBox.value.scrollTop = messagesBox.value.scrollHeight;
  }
}

function clearReconnectTimer() {
  if (reconnectTimer) {
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }
}

function closeSocket() {
  manualClose = true;
  clearReconnectTimer();
  if (socket) {
    socket.onclose = null;
    socket.onerror = null;
    socket.close();
    socket = null;
  }
  wsStatus.value = "desconectado";
}

function scheduleReconnect(roomId) {
  if (manualClose || !activeRoom.value || activeRoom.value.id !== roomId)
    return;
  clearReconnectTimer();

  const delay = Math.min(1000 * 2 ** reconnectAttempts, 10000);
  reconnectAttempts += 1;
  wsStatus.value = `reconectando em ${Math.round(delay / 1000)}s...`;

  reconnectTimer = setTimeout(() => {
    connectWebSocket(roomId);
  }, delay);
}

function isParticipant(room) {
  return (room.participants || []).some(
    (p) => p.username === currentUser.value,
  );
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

async function joinRoomById() {
  joinError.value = "";
  const id = Number(joinRoomId.value);
  if (!id) return;

  try {
    const { data } = await api.post(`/chat/rooms/${id}/join/`);
    const index = rooms.value.findIndex((r) => r.id === data.id);
    if (index >= 0) {
      rooms.value[index] = data;
    } else {
      rooms.value.unshift(data);
    }
    joinRoomId.value = "";
    await selectRoom(data);
  } catch {
    joinError.value = "Sala não encontrada.";
  }
}

async function connectWebSocket(roomId) {
  manualClose = false;
  clearReconnectTimer();

  if (socket) {
    socket.onclose = null;
    socket.onerror = null;
    socket.close();
    socket = null;
  }

  wsStatus.value = "conectando...";
  const wsUrl = await getWsUrl(roomId);
  socket = new WebSocket(wsUrl);

  socket.onopen = () => {
    reconnectAttempts = 0;
    wsStatus.value = "conectado";
  };

  socket.onmessage = async (event) => {
    const payload = JSON.parse(event.data);
    messages.value.push(payload);
    await scrollToBottom();
  };

  socket.onerror = () => {
    // O evento onclose será disparado logo em seguida
  };

  socket.onclose = (event) => {
    if (manualClose) {
      wsStatus.value = "desconectado";
      return;
    }
    if (event.code === 4001) {
      wsStatus.value = "renovando sessão...";
    }
    scheduleReconnect(roomId);
  };
}

async function selectRoom(room) {
  joinError.value = "";
  let targetRoom = room;

  if (!isParticipant(targetRoom)) {
    const { data } = await api.post(`/chat/rooms/${targetRoom.id}/join/`);
    targetRoom = data;
    const index = rooms.value.findIndex((r) => r.id === data.id);
    if (index >= 0) rooms.value[index] = data;
  }

  activeRoom.value = targetRoom;
  messages.value = [];
  const { data } = await api.get(`/chat/rooms/${targetRoom.id}/messages/`);
  messages.value = data;
  await scrollToBottom();
  await connectWebSocket(targetRoom.id);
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

function isOwnMessage(msg) {
  return msg.sender?.username === currentUser.value;
}
</script>

<template>
  <div style="display: flex; height: 100vh; font-family: sans-serif">
    <aside
      style="
        width: 300px;
        border-right: 1px solid #ddd;
        padding: 1rem;
        display: flex;
        flex-direction: column;
        gap: 1rem;
      "
    >
      <div
        style="
          display: flex;
          justify-content: space-between;
          align-items: center;
        "
      >
        <strong>{{ currentUser }}</strong>
        <button @click="logout" style="cursor: pointer">Sair</button>
      </div>

      <form @submit.prevent="createRoom" style="display: flex; gap: 0.4rem">
        <input
          v-model="newRoomName"
          type="text"
          placeholder="Nova sala..."
          style="flex: 1; padding: 0.45rem"
        />
        <button type="submit" style="padding: 0.45rem 0.7rem; cursor: pointer">
          +
        </button>
      </form>

      <form @submit.prevent="joinRoomById" style="display: flex; gap: 0.4rem">
        <input
          v-model="joinRoomId"
          type="number"
          min="1"
          placeholder="ID da sala..."
          style="flex: 1; padding: 0.45rem"
        />
        <button type="submit" style="padding: 0.45rem 0.7rem; cursor: pointer">
          Entrar
        </button>
      </form>
      <p
        v-if="joinError"
        style="color: #c62828; margin: -0.5rem 0 0; font-size: 0.85rem"
      >
        {{ joinError }}
      </p>

      <div
        style="
          display: flex;
          flex-direction: column;
          gap: 0.35rem;
          overflow-y: auto;
        "
      >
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
          <div>
            <strong>#{{ room.id }}</strong> — {{ room.name }}
          </div>
          <small style="color: #555">
            {{ isParticipant(room) ? "Participante" : "Clique para entrar" }}
          </small>
        </button>
      </div>
    </aside>

    <section
      style="flex: 1; display: flex; flex-direction: column; padding: 1rem"
    >
      <template v-if="activeRoom">
        <header
          style="
            border-bottom: 1px solid #ddd;
            padding-bottom: 0.6rem;
            display: flex;
            justify-content: space-between;
          "
        >
          <h2 style="margin: 0">
            #{{ activeRoom.id }} — {{ activeRoom.name }}
          </h2>
          <small>WS: {{ wsStatus }}</small>
        </header>

        <div
          ref="messagesBox"
          style="
            flex: 1;
            overflow-y: auto;
            padding: 1rem 0;
            display: flex;
            flex-direction: column;
            gap: 0.6rem;
          "
        >
          <div
            v-for="msg in messages"
            :key="msg.id"
            :style="{
              alignSelf: isOwnMessage(msg) ? 'flex-end' : 'flex-start',
              padding: '0.55rem 0.8rem',
              borderRadius: '8px',
              background: isOwnMessage(msg) ? '#d1e7ff' : '#f1f3f5',
              maxWidth: '70%',
              textAlign: isOwnMessage(msg) ? 'right' : 'left',
            }"
          >
            <small
              v-if="!isOwnMessage(msg)"
              style="
                display: block;
                font-weight: bold;
                margin-bottom: 0.2rem;
                color: #333;
              "
            >
              {{ msg.sender?.username }}
            </small>
            <span>{{ msg.content }}</span>
          </div>
        </div>

        <form
          @submit.prevent="sendMessage"
          style="
            display: flex;
            gap: 0.5rem;
            border-top: 1px solid #ddd;
            padding-top: 0.75rem;
          "
        >
          <input
            v-model="newMessage"
            type="text"
            placeholder="Digite uma mensagem..."
            style="flex: 1; padding: 0.6rem"
          />
          <button type="submit" style="padding: 0.6rem 1rem; cursor: pointer">
            Enviar
          </button>
        </form>
      </template>

      <div v-else style="margin: auto; color: #666">
        Crie, entre pelo ID ou selecione uma sala para começar a conversar.
      </div>
    </section>
  </div>
</template>
