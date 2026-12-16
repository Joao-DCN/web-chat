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
  if (manualClose || !activeRoom.value || activeRoom.value.id !== roomId) return;
  clearReconnectTimer();

  const delay = Math.min(1000 * 2 ** reconnectAttempts, 10000);
  reconnectAttempts += 1;
  wsStatus.value = `reconectando em ${Math.round(delay / 1000)}s...`;

  reconnectTimer = setTimeout(() => {
    connectWebSocket(roomId);
  }, delay);
}

function isParticipant(room) {
  return (room.participants || []).some((p) => p.username === currentUser.value);
}

function isOwnMessage(msg) {
  return msg.sender?.username === currentUser.value;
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

  socket.onerror = () => {};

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
</script>

<template>
  <div class="flex h-screen bg-slate-100 text-slate-800">
    <!-- Barra lateral de salas -->
    <aside class="w-80 bg-white border-r border-slate-200 p-4 flex flex-col gap-4">
      <div class="flex items-center justify-between pb-3 border-b border-slate-100">
        <div class="flex items-center gap-2">
          <span class="h-2.5 w-2.5 rounded-full bg-emerald-500"></span>
          <strong class="text-sm font-semibold">{{ currentUser }}</strong>
        </div>
        <button
          @click="logout"
          class="text-xs px-2.5 py-1 rounded-md border border-slate-300 hover:bg-slate-50 transition cursor-pointer"
        >
          Sair
        </button>
      </div>

      <form @submit.prevent="createRoom" class="flex gap-2">
        <input
          v-model="newRoomName"
          type="text"
          placeholder="Nova sala..."
          class="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
        <button
          type="submit"
          class="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium transition cursor-pointer"
        >
          +
        </button>
      </form>

      <form @submit.prevent="joinRoomById" class="flex gap-2">
        <input
          v-model="joinRoomId"
          type="number"
          min="1"
          placeholder="ID da sala..."
          class="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
        <button
          type="submit"
          class="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-900 text-white text-sm font-medium transition cursor-pointer"
        >
          Entrar
        </button>
      </form>
      <p v-if="joinError" class="text-xs text-red-600 -mt-2">
        {{ joinError }}
      </p>

      <div class="flex flex-col gap-1.5 overflow-y-auto flex-1 pr-1">
        <button
          v-for="room in rooms"
          :key="room.id"
          @click="selectRoom(room)"
          :class="[
            'text-left p-2.5 rounded-lg border transition cursor-pointer',
            activeRoom?.id === room.id
              ? 'bg-blue-50 border-blue-300 text-blue-950'
              : 'bg-slate-50 hover:bg-slate-100 border-slate-200 text-slate-800',
          ]"
        >
          <div class="text-sm font-medium truncate">
            <span class="text-slate-400">#{{ room.id }}</span> — {{ room.name }}
          </div>
          <div class="text-xs text-slate-500 mt-0.5">
            {{ isParticipant(room) ? "Participante" : "Clique para entrar" }}
          </div>
        </button>
      </div>
    </aside>

    <!-- Área principal de mensagens -->
    <section class="flex-1 flex flex-col bg-slate-50">
      <template v-if="activeRoom">
        <header class="bg-white border-b border-slate-200 px-6 py-3.5 flex items-center justify-between">
          <h2 class="text-base font-semibold text-slate-800">
            <span class="text-slate-400">#{{ activeRoom.id }}</span> — {{ activeRoom.name }}
          </h2>
          <span
            :class="[
              'text-xs font-medium px-2.5 py-1 rounded-full',
              wsStatus === 'conectado'
                ? 'bg-emerald-100 text-emerald-700'
                : 'bg-amber-100 text-amber-800',
            ]"
          >
            WS: {{ wsStatus }}
          </span>
        </header>

        <div
          ref="messagesBox"
          class="flex-1 overflow-y-auto px-6 py-4 flex flex-col gap-2.5"
        >
          <div
            v-for="msg in messages"
            :key="msg.id"
            :class="[
              'max-w-[70%] rounded-2xl px-3.5 py-2 text-sm shadow-2xs',
              isOwnMessage(msg)
                ? 'self-end bg-blue-600 text-white rounded-br-xs'
                : 'self-start bg-white border border-slate-200 text-slate-800 rounded-bl-xs',
            ]"
          >
            <div
              v-if="!isOwnMessage(msg)"
              class="text-[11px] font-semibold text-slate-500 mb-0.5"
            >
              {{ msg.sender?.username }}
            </div>
            <div class="break-words">{{ msg.content }}</div>
          </div>
        </div>

        <form
          @submit.prevent="sendMessage"
          class="bg-white border-t border-slate-200 px-6 py-3.5 flex gap-2"
        >
          <input
            v-model="newMessage"
            type="text"
            placeholder="Digite uma mensagem..."
            class="flex-1 rounded-lg border border-slate-300 px-3.5 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
          />
          <button
            type="submit"
            class="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium transition cursor-pointer"
          >
            Enviar
          </button>
        </form>
      </template>

      <div v-else class="m-auto text-sm text-slate-500">
        Crie, entre pelo ID ou selecione uma sala para começar a conversar.
      </div>
    </section>
  </div>
</template>