<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import api, { getWsUrl } from "../services/api";

const router = useRouter();
const currentUser = ref(localStorage.getItem("username") || "");
const currentUserId = ref(null);
const copiedId = ref(false);

const THEME_STORAGE_KEY = "theme_mode"; // "system" | "light" | "dark"
const themeMode = ref(localStorage.getItem(THEME_STORAGE_KEY) || "system");
let themeMediaQuery = null;
let themeMediaListener = null;

function resolveIsDark(mode) {
  if (mode === "dark") return true;
  if (mode === "light") return false;
  return window.matchMedia?.("(prefers-color-scheme: dark)")?.matches ?? false;
}

function applyTheme(mode) {
  document.documentElement.classList.toggle("dark", resolveIsDark(mode));
}

function setTheme(mode) {
  if (!["system", "light", "dark"].includes(mode)) return;
  themeMode.value = mode;
  localStorage.setItem(THEME_STORAGE_KEY, mode);
  applyTheme(mode);
}

const activeTab = ref("rooms"); // "rooms" | "contacts"

const rooms = ref([]);
const activeRoom = ref(null);
const unreadRoomIds = ref([]);
const messages = ref([]);
const newRoomName = ref("");
const joinRoomId = ref("");
const joinError = ref("");
const newMessage = ref("");
const wsStatus = ref("desconectado");
const messagesBox = ref(null);

const contacts = ref([]);
const contactUserId = ref("");
const contactAlias = ref("");
const contactError = ref("");
const editingContactId = ref(null);
const editingAlias = ref("");

const quickAliasInput = ref("");
const showQuickAliasForm = ref(false);

const socketsByRoom = new Map();
const reconnectTimers = new Map();
const reconnectAttemptsByRoom = new Map();
let manualClose = false;
let presenceHeartbeatTimer = null;

const unreadSet = computed(() => new Set(unreadRoomIds.value));

function getRoomActivityTime(room) {
  const raw = room.last_activity_at || room.created_at;
  const parsed = raw ? Date.parse(raw) : 0;
  return Number.isNaN(parsed) ? 0 : parsed;
}

const sortedRooms = computed(() => {
  return [...rooms.value].sort(
    (a, b) => getRoomActivityTime(b) - getRoomActivityTime(a)
  );
});

const typingByRoom = ref({});
let typingTimeout = null;
let isTypingSent = false;

const activeRoomTypingText = computed(() => {
  const roomId = activeRoom.value?.id;
  if (!roomId) return "";

  const roomTypers = typingByRoom.value[roomId] || {};
  const names = Object.values(roomTypers);

  if (names.length === 0) return "";
  if (names.length === 1) return `${names[0]} está digitando...`;
  return `${names.join(", ")} estão digitando...`;
});

const onlineUserIds = ref(new Set());

function setUserOnline(userId, isOnline) {
  if (!userId) return;
  const next = new Set(onlineUserIds.value);
  if (isOnline) {
    next.add(userId);
  } else {
    next.delete(userId);
  }
  onlineUserIds.value = next;
}

function isUserOnline(userId) {
  return Boolean(userId) && onlineUserIds.value.has(userId);
}

async function fetchPresenceForUsers(userIds) {
  const cleanIds = [
    ...new Set((userIds || []).map((id) => Number(id)).filter((id) => id > 0)),
  ];
  if (cleanIds.length === 0) return;

  try {
    const { data } = await api.get("/chat/presence/", {
      params: { ids: cleanIds.join(",") },
    });
    const onlineSet = new Set(data.online_user_ids || []);
    for (const id of cleanIds) {
      setUserOnline(id, onlineSet.has(id));
    }
  } catch {
    // Mantém estado atual em caso de falha transitória
  }
}

async function refreshPresence() {
  const ids = [
    ...contacts.value.map((c) => c.contact?.id),
    ...rooms.value
      .filter((r) => r.is_direct && r.other_user?.id)
      .map((r) => r.other_user.id),
  ];
  await fetchPresenceForUsers(ids);
}

function sendPresencePing() {
  for (const sock of socketsByRoom.values()) {
    if (sock && sock.readyState === WebSocket.OPEN) {
      sock.send(JSON.stringify({ type: "ping" }));
    }
  }
}

function startPresenceHeartbeat() {
  stopPresenceHeartbeat();
  presenceHeartbeatTimer = setInterval(() => {
    sendPresencePing();
  }, 25000);
}

function stopPresenceHeartbeat() {
  if (presenceHeartbeatTimer) {
    clearInterval(presenceHeartbeatTimer);
    presenceHeartbeatTimer = null;
  }
}

function touchRoomActivity(roomId, timestamp = null) {
  const isoTime = timestamp || new Date().toISOString();
  rooms.value = rooms.value.map((room) =>
    room.id === roomId ? { ...room, last_activity_at: isoTime } : room
  );
}

function hasUnread(roomId) {
  return unreadSet.value.has(roomId);
}

function markUnread(roomId) {
  if (!unreadSet.value.has(roomId)) {
    unreadRoomIds.value = [...unreadRoomIds.value, roomId];
  }
}

function clearUnread(roomId) {
  if (unreadSet.value.has(roomId)) {
    unreadRoomIds.value = unreadRoomIds.value.filter((id) => id !== roomId);
  }
}

async function markRoomAsReadOnServer(roomId) {
  try {
    await api.post(`/chat/rooms/${roomId}/read/`);
  } catch {
    // Evita travar a UI caso a requisição falhe
  }
}

async function scrollToBottom() {
  await nextTick();
  if (messagesBox.value) {
    messagesBox.value.scrollTop = messagesBox.value.scrollHeight;
  }
}

function closeRoomSocket(roomId) {
  const timer = reconnectTimers.get(roomId);
  if (timer) {
    clearTimeout(timer);
    reconnectTimers.delete(roomId);
  }

  const sock = socketsByRoom.get(roomId);
  if (sock) {
    sock.onclose = null;
    sock.onerror = null;
    sock.close();
    socketsByRoom.delete(roomId);
  }
}

function setRoomTyping(roomId, userId, username, isTyping) {
  if (!roomId || !userId || userId === currentUserId.value) return;

  const currentMap = { ...(typingByRoom.value[roomId] || {}) };
  if (isTyping) {
    currentMap[userId] = username;
  } else {
    delete currentMap[userId];
  }

  typingByRoom.value = {
    ...typingByRoom.value,
    [roomId]: currentMap,
  };
}

function clearRoomTyping(roomId) {
  if (!roomId || !typingByRoom.value[roomId]) return;
  const next = { ...typingByRoom.value };
  delete next[roomId];
  typingByRoom.value = next;
}

function sendTypingStatus(roomId, isTyping) {
  if (!roomId) return;
  const socket = socketsByRoom.get(roomId);
  if (socket && socket.readyState === WebSocket.OPEN) {
    socket.send(
      JSON.stringify({
        type: "typing",
        is_typing: isTyping,
      })
    );
  }
}

function stopTyping(roomId = activeRoom.value?.id) {
  clearTimeout(typingTimeout);
  typingTimeout = null;

  if (isTypingSent && roomId) {
    sendTypingStatus(roomId, false);
  }
  isTypingSent = false;
}

function handleTypingInput() {
  const roomId = activeRoom.value?.id;
  if (!roomId) return;

  if (!isTypingSent) {
    isTypingSent = true;
    sendTypingStatus(roomId, true);
  }

  clearTimeout(typingTimeout);
  typingTimeout = setTimeout(() => {
    stopTyping(roomId);
  }, 2000);
}

function closeAllSockets() {
  manualClose = true;
  stopTyping();
  stopPresenceHeartbeat();
  for (const roomId of Array.from(socketsByRoom.keys())) {
    closeRoomSocket(roomId);
  }
  for (const timer of reconnectTimers.values()) {
    clearTimeout(timer);
  }
  reconnectTimers.clear();
  onlineUserIds.value = new Set();
  wsStatus.value = "desconectado";
}

function scheduleReconnect(roomId) {
  if (manualClose) return;
  const attempts = reconnectAttemptsByRoom.get(roomId) || 0;
  const delay = Math.min(1000 * 2 ** attempts, 10000);
  reconnectAttemptsByRoom.set(roomId, attempts + 1);

  if (activeRoom.value?.id === roomId) {
    wsStatus.value = `reconectando em ${Math.round(delay / 1000)}s...`;
  }

  const timer = setTimeout(() => {
    connectRoomSocket(roomId);
  }, delay);
  reconnectTimers.set(roomId, timer);
}

function isParticipant(room) {
  return (room.participants || []).some((p) => p.username === currentUser.value);
}

function isOwnMessage(msg) {
  return msg.sender?.username === currentUser.value;
}

function findContactByUserId(userId) {
  return contacts.value.find((c) => c.contact?.id === userId) || null;
}

function openQuickAliasEditor() {
  if (!activeRoom.value?.other_user) return;
  contactError.value = "";
  const existing = findContactByUserId(activeRoom.value.other_user.id);
  quickAliasInput.value = existing ? existing.alias : "";
  showQuickAliasForm.value = true;
}

async function saveQuickAlias() {
  if (!activeRoom.value?.other_user) return;
  const targetId = activeRoom.value.other_user.id;
  const alias = quickAliasInput.value.trim();
  if (!alias) {
    contactError.value = "Digite um nome para o contato.";
    return;
  }

  try {
    const existing = findContactByUserId(targetId);
    if (existing) {
      await api.patch(`/chat/contacts/${targetId}/`, { alias });
    } else {
      await api.post("/chat/contacts/", { contact_id: targetId, alias });
    }

    showQuickAliasForm.value = false;
    quickAliasInput.value = "";
    await Promise.all([fetchContacts(), fetchRooms()]);
    await refreshPresence();

    const refreshed = rooms.value.find((r) => r.id === activeRoom.value.id);
    if (refreshed) activeRoom.value = refreshed;
  } catch (err) {
    contactError.value = extractApiError(err, "Erro ao salvar contato.");
  }
}

async function fetchMe() {
  try {
    const { data } = await api.get("/chat/me/");
    currentUserId.value = data.id;
    if (data.username) {
      currentUser.value = data.username;
      localStorage.setItem("username", data.username);
    }
  } catch {
    // Mantém username local se falhar
  }
}

async function copyMyId() {
  if (!currentUserId.value) return;
  try {
    await navigator.clipboard.writeText(String(currentUserId.value));
    copiedId.value = true;
    setTimeout(() => {
      copiedId.value = false;
    }, 1500);
  } catch {
    copiedId.value = false;
  }
}

async function fetchRooms() {
  const { data } = await api.get("/chat/rooms/");
  rooms.value = data;
  unreadRoomIds.value = data.filter((r) => r.has_unread).map((r) => r.id);
}

async function fetchContacts() {
  const { data } = await api.get("/chat/contacts/");
  contacts.value = data;
}

function extractApiError(err, fallback) {
  const data = err?.response?.data;
  if (!data) return fallback;
  if (typeof data.detail === "string") return data.detail;
  const firstKey = Object.keys(data)[0];
  if (firstKey && Array.isArray(data[firstKey]) && data[firstKey].length > 0) {
    return data[firstKey][0];
  }
  return fallback;
}

async function addContact() {
  contactError.value = "";
  const targetId = Number(contactUserId.value);
  const alias = contactAlias.value.trim();

  if (!targetId || !alias) {
    contactError.value = "Informe o ID do usuário e o nome do contato.";
    return;
  }

  try {
    const { data } = await api.post("/chat/contacts/", {
      contact_id: targetId,
      alias,
    });
    contacts.value = [...contacts.value, data].sort((a, b) =>
      a.alias.localeCompare(b.alias)
    );
    contactUserId.value = "";
    contactAlias.value = "";
    await fetchRooms();
    await fetchPresenceForUsers([targetId]);
  } catch (err) {
    contactError.value = extractApiError(err, "Não foi possível salvar o contato.");
  }
}

function startEditContact(item) {
  contactError.value = "";
  editingContactId.value = item.contact.id;
  editingAlias.value = item.alias;
}

function cancelEditContact() {
  editingContactId.value = null;
  editingAlias.value = "";
}

async function saveContactAlias(targetUserId) {
  contactError.value = "";
  const trimmed = editingAlias.value.trim();
  if (!trimmed) {
    contactError.value = "O nome do contato não pode ficar vazio.";
    return;
  }

  try {
    const { data } = await api.patch(`/chat/contacts/${targetUserId}/`, {
      alias: trimmed,
    });
    contacts.value = contacts.value
      .map((c) => (c.contact.id === targetUserId ? data : c))
      .sort((a, b) => a.alias.localeCompare(b.alias));
    cancelEditContact();
    await fetchRooms();
    if (activeRoom.value) {
      const updatedActive = rooms.value.find((r) => r.id === activeRoom.value.id);
      if (updatedActive) activeRoom.value = updatedActive;
    }
  } catch (err) {
    contactError.value = extractApiError(err, "Erro ao renomear contato.");
  }
}

async function deleteContact(targetUserId) {
  contactError.value = "";
  try {
    await api.delete(`/chat/contacts/${targetUserId}/`);
    contacts.value = contacts.value.filter((c) => c.contact.id !== targetUserId);
    if (editingContactId.value === targetUserId) {
      cancelEditContact();
    }
    await fetchRooms();
    if (activeRoom.value) {
      const updatedActive = rooms.value.find((r) => r.id === activeRoom.value.id);
      if (updatedActive) activeRoom.value = updatedActive;
    }
  } catch (err) {
    contactError.value = extractApiError(err, "Erro ao remover contato.");
  }
}

async function openDirectRoom(targetUserId) {
  contactError.value = "";
  try {
    const { data } = await api.post("/chat/rooms/direct/", {
      user_id: targetUserId,
    });
    const index = rooms.value.findIndex((r) => r.id === data.id);
    if (index >= 0) {
      rooms.value[index] = data;
    } else {
      rooms.value.unshift(data);
    }
    activeTab.value = "rooms";
    await selectRoom(data);
  } catch (err) {
    contactError.value = extractApiError(err, "Não foi possível abrir a conversa.");
  }
}

async function connectRoomSocket(roomId) {
  if (manualClose) return;
  closeRoomSocket(roomId);

  if (activeRoom.value?.id === roomId) {
    wsStatus.value = "conectando...";
  }

  const wsUrl = await getWsUrl(roomId);
  const sock = new WebSocket(wsUrl);
  socketsByRoom.set(roomId, sock);

  sock.onopen = () => {
    reconnectAttemptsByRoom.set(roomId, 0);
    if (activeRoom.value?.id === roomId) {
      wsStatus.value = "conectado";
    }
    sock.send(JSON.stringify({ type: "ping" }));
  };

  sock.onmessage = async (event) => {
    const payload = JSON.parse(event.data);

    if (payload.type === "presence") {
      setUserOnline(payload.user_id, Boolean(payload.is_online));
      return;
    }

    if (payload.type === "typing") {
      setRoomTyping(
        roomId,
        payload.user_id,
        payload.username,
        Boolean(payload.is_typing)
      );
      return;
    }

    const isCurrentRoom = activeRoom.value?.id === roomId;
    const isOwn = payload.sender?.username === currentUser.value;

    touchRoomActivity(roomId, payload.created_at);

    if (isCurrentRoom) {
      messages.value.push(payload);
      await scrollToBottom();
    }

    if (!isOwn && (!isCurrentRoom || document.hidden)) {
      markUnread(roomId);
    } else if (isCurrentRoom && !document.hidden) {
      clearUnread(roomId);
      if (!isOwn) {
        await markRoomAsReadOnServer(roomId);
      }
    }
  };

  sock.onerror = () => { };

  sock.onclose = (event) => {
    socketsByRoom.delete(roomId);
    if (manualClose) {
      if (activeRoom.value?.id === roomId) {
        wsStatus.value = "desconectado";
      }
      return;
    }
    if (event.code === 4001 && activeRoom.value?.id === roomId) {
      wsStatus.value = "renovando sessão...";
    }
    scheduleReconnect(roomId);
  };
}

async function syncRoomSockets() {
  const participantRoomIds = new Set(
    rooms.value.filter((r) => isParticipant(r)).map((r) => r.id)
  );

  for (const connectedId of Array.from(socketsByRoom.keys())) {
    if (!participantRoomIds.has(connectedId)) {
      closeRoomSocket(connectedId);
    }
  }

  for (const roomId of participantRoomIds) {
    if (!socketsByRoom.has(roomId)) {
      await connectRoomSocket(roomId);
    }
  }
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

async function selectRoom(room) {
  const previousRoomId = activeRoom.value?.id;
  if (previousRoomId && previousRoomId !== room.id) {
    stopTyping(previousRoomId);
  }

  joinError.value = "";
  showQuickAliasForm.value = false;
  quickAliasInput.value = "";
  let targetRoom = room;

  if (!isParticipant(targetRoom)) {
    const { data } = await api.post(`/chat/rooms/${targetRoom.id}/join/`);
    targetRoom = data;
    const index = rooms.value.findIndex((r) => r.id === data.id);
    if (index >= 0) rooms.value[index] = data;
  }

  activeRoom.value = targetRoom;
  clearUnread(targetRoom.id);
  await markRoomAsReadOnServer(targetRoom.id);

  const existingSock = socketsByRoom.get(targetRoom.id);
  wsStatus.value =
    existingSock?.readyState === WebSocket.OPEN ? "conectado" : "conectando...";

  messages.value = [];
  const { data } = await api.get(`/chat/rooms/${targetRoom.id}/messages/`);
  messages.value = data;
  await scrollToBottom();

  await syncRoomSockets();
}

function sendMessage() {
  const text = newMessage.value.trim();
  if (!text || !activeRoom.value) return;
  const roomId = activeRoom.value.id;
  const sock = socketsByRoom.get(roomId);
  if (!sock || sock.readyState !== WebSocket.OPEN) return;
  sock.send(JSON.stringify({ content: text }));
  stopTyping(roomId);
  touchRoomActivity(roomId);
  newMessage.value = "";
}

async function handleVisibilityChange() {
  if (!document.hidden) {
    sendPresencePing();
    await refreshPresence();
    if (activeRoom.value) {
      clearUnread(activeRoom.value.id);
      await markRoomAsReadOnServer(activeRoom.value.id);
    }
  }
}

function logout() {
  closeAllSockets();
  localStorage.removeItem("access_token");
  localStorage.removeItem("refresh_token");
  localStorage.removeItem("username");
  router.push("/login");
}

onMounted(async () => {
  manualClose = false;
  applyTheme(themeMode.value);

  if (window.matchMedia) {
    themeMediaQuery = window.matchMedia("(prefers-color-scheme: dark)");
    themeMediaListener = () => {
      if (themeMode.value === "system") {
        applyTheme("system");
      }
    };
    themeMediaQuery.addEventListener("change", themeMediaListener);
  }

  document.addEventListener("visibilitychange", handleVisibilityChange);
  await fetchMe();
  await Promise.all([fetchRooms(), fetchContacts()]);
  await refreshPresence();
  await syncRoomSockets();
  startPresenceHeartbeat();
});

onBeforeUnmount(() => {
  if (themeMediaQuery && themeMediaListener) {
    themeMediaQuery.removeEventListener("change", themeMediaListener);
    themeMediaQuery = null;
    themeMediaListener = null;
  }
  document.removeEventListener("visibilitychange", handleVisibilityChange);
  closeAllSockets();
});
</script>

<template>
  <div class="flex h-screen bg-slate-100 dark:bg-slate-950 text-slate-800 dark:text-slate-100 overflow-hidden">
    <!-- Barra lateral -->
    <aside
      class="w-80 shrink-0 bg-white dark:bg-slate-900 border-r border-slate-200 dark:border-slate-800 p-4 flex flex-col gap-3.5 overflow-hidden">
      <!-- Perfil + ID compartilhável -->
      <div class="flex items-center justify-between pb-3 border-b border-slate-100 dark:border-slate-800 gap-2">
        <div class="min-w-0">
          <div class="flex items-center gap-2">
            <span class="h-2.5 w-2.5 rounded-full bg-emerald-500 shrink-0"></span>
            <strong class="text-sm font-semibold truncate">{{ currentUser }}</strong>
          </div>
          <div v-if="currentUserId" class="flex items-center gap-1.5 mt-1">
            <span
              class="text-[11px] font-mono bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 px-1.5 py-0.5 rounded">
              ID #{{ currentUserId }}
            </span>
            <button type="button" @click="copyMyId"
              class="text-[11px] text-blue-600 dark:text-blue-400 hover:underline cursor-pointer">
              {{ copiedId ? "Copiado!" : "Copiar" }}
            </button>
          </div>
        </div>

        <button @click="logout"
          class="text-xs px-2.5 py-1 rounded-md border border-slate-300 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 transition cursor-pointer shrink-0">
          Sair
        </button>
      </div>

      <!-- Seletor de tema -->
      <div class="flex items-center justify-between gap-2">
        <span class="text-[11px] font-medium text-slate-500 dark:text-slate-400">
          Tema
        </span>
        <div
          class="grid grid-cols-3 gap-0.5 bg-slate-100 dark:bg-slate-800 p-0.5 rounded-lg border border-slate-200/70 dark:border-slate-700">
          <button type="button" @click="setTheme('system')" :class="[
            'px-2 py-1 text-[11px] font-medium rounded-md transition cursor-pointer',
            themeMode === 'system'
              ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-2xs'
              : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200',
          ]">
            Auto
          </button>
          <button type="button" @click="setTheme('light')" :class="[
            'px-2 py-1 text-[11px] font-medium rounded-md transition cursor-pointer',
            themeMode === 'light'
              ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-2xs'
              : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200',
          ]">
            Claro
          </button>
          <button type="button" @click="setTheme('dark')" :class="[
            'px-2 py-1 text-[11px] font-medium rounded-md transition cursor-pointer',
            themeMode === 'dark'
              ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-2xs'
              : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200',
          ]">
            Escuro
          </button>
        </div>
      </div>

      <!-- Abas Salas / Contatos -->
      <div class="grid grid-cols-2 gap-1 bg-slate-100 dark:bg-slate-800 p-1 rounded-lg">
        <button type="button" @click="activeTab = 'rooms'" :class="[
          'py-1.5 text-xs font-medium rounded-md transition cursor-pointer',
          activeTab === 'rooms'
            ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-2xs'
            : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200',
        ]">
          Salas
        </button>
        <button type="button" @click="activeTab = 'contacts'" :class="[
          'py-1.5 text-xs font-medium rounded-md transition cursor-pointer',
          activeTab === 'contacts'
            ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-2xs'
            : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200',
        ]">
          Contatos ({{ contacts.length }})
        </button>
      </div>

      <!-- Aba SALAS -->
      <template v-if="activeTab === 'rooms'">
        <form @submit.prevent="createRoom" class="flex gap-2 min-w-0">
          <input v-model="newRoomName" type="text" placeholder="Nova sala..."
            class="flex-1 min-w-0 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500" />
          <button type="submit"
            class="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium transition cursor-pointer shrink-0">
            +
          </button>
        </form>

        <form @submit.prevent="joinRoomById" class="flex gap-2 min-w-0">
          <input v-model="joinRoomId" type="number" min="1" placeholder="ID da sala..."
            class="flex-1 min-w-0 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500" />
          <button type="submit"
            class="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-900 dark:bg-slate-700 dark:hover:bg-slate-600 text-white text-sm font-medium transition cursor-pointer shrink-0">
            Entrar
          </button>
        </form>
        <p v-if="joinError" class="text-xs text-red-600 dark:text-red-400 -mt-1">
          {{ joinError }}
        </p>

        <div class="flex flex-col gap-1.5 overflow-y-auto flex-1 pr-1 min-w-0">
          <button v-for="room in sortedRooms" :key="room.id" @click="selectRoom(room)" :class="[
            'text-left p-2.5 rounded-lg border transition cursor-pointer flex items-center justify-between gap-2 min-w-0',
            activeRoom?.id === room.id
              ? 'bg-blue-50 dark:bg-blue-950/60 border-blue-300 dark:border-blue-700 text-blue-950 dark:text-blue-100'
              : hasUnread(room.id)
                ? 'bg-amber-100 hover:bg-amber-200 dark:bg-amber-950/60 dark:hover:bg-amber-900/60 border-amber-400 dark:border-amber-700 text-amber-950 dark:text-amber-100'
                : room.is_direct
                  ? 'bg-indigo-50/60 hover:bg-indigo-100/70 dark:bg-indigo-950/40 dark:hover:bg-indigo-950/60 border-indigo-200 dark:border-indigo-800/70 text-slate-800 dark:text-slate-100'
                  : 'bg-slate-50 hover:bg-slate-100 dark:bg-slate-800/70 dark:hover:bg-slate-800 border-slate-200 dark:border-slate-700 text-slate-800 dark:text-slate-100',
          ]">
            <div class="min-w-0 flex-1">
              <div class="flex items-center gap-1.5 min-w-0">
                <span class="text-sm font-medium truncate">
                  <template v-if="!room.is_direct">
                    <span class="text-slate-400 dark:text-slate-500">#{{ room.id }}</span> —
                  </template>
                  {{ room.name }}
                </span>
                <span v-if="room.is_direct"
                  class="text-[10px] font-semibold uppercase tracking-wide px-1.5 py-0.5 rounded bg-indigo-100 dark:bg-indigo-900/70 text-indigo-700 dark:text-indigo-300 border border-indigo-200 dark:border-indigo-700 shrink-0">
                  Particular
                </span>
              </div>
              <div class="text-xs text-slate-500 dark:text-slate-400 mt-0.5 truncate">
                <template v-if="room.is_direct && room.other_user">
                  Contato ID #{{ room.other_user.id }}
                </template>
                <template v-else-if="room.is_direct">
                  Conversa particular
                </template>
                <template v-else>
                  {{ isParticipant(room) ? "Sala · Participante" : "Sala · Clique para entrar" }}
                </template>
              </div>
            </div>
            <span v-if="hasUnread(room.id) && activeRoom?.id !== room.id"
              class="h-2.5 w-2.5 rounded-full bg-amber-500 shrink-0" title="Nova mensagem não visualizada"></span>
          </button>
        </div>
      </template>

      <!-- Aba CONTATOS -->
      <template v-else>
        <form @submit.prevent="addContact"
          class="flex flex-col gap-2 bg-slate-50 dark:bg-slate-800/70 p-2.5 rounded-lg border border-slate-200 dark:border-slate-700 min-w-0">
          <input v-model="contactUserId" type="number" min="1" placeholder="ID do usuário..."
            class="w-full min-w-0 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 px-2.5 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500" />
          <div class="flex items-center gap-2 min-w-0">
            <input v-model="contactAlias" type="text" placeholder="Como salvar o nome..."
              class="flex-1 min-w-0 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 px-2.5 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500" />
            <button type="submit"
              class="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-medium transition cursor-pointer shrink-0 whitespace-nowrap">
              Salvar
            </button>
          </div>
        </form>

        <p v-if="contactError" class="text-xs text-red-600 dark:text-red-400 -mt-1">
          {{ contactError }}
        </p>

        <div class="flex flex-col gap-2 overflow-y-auto flex-1 pr-1 min-w-0">
          <div v-for="item in contacts" :key="item.id"
            class="p-2.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/70 flex flex-col gap-2 min-w-0">
            <template v-if="editingContactId === item.contact.id">
              <input v-model="editingAlias" type="text"
                class="w-full min-w-0 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 px-2 py-1 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500" />
              <div class="flex justify-end gap-1.5 flex-wrap">
                <button type="button" @click="cancelEditContact"
                  class="text-xs px-2 py-1 rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 hover:bg-slate-100 dark:hover:bg-slate-800 cursor-pointer shrink-0">
                  Cancelar
                </button>
                <button type="button" @click="saveContactAlias(item.contact.id)"
                  class="text-xs px-2.5 py-1 rounded bg-blue-600 hover:bg-blue-700 text-white font-medium cursor-pointer shrink-0">
                  Salvar nome
                </button>
              </div>
            </template>

            <template v-else>
              <div class="flex items-start justify-between gap-2 min-w-0">
                <div class="min-w-0 flex-1">
                  <div class="flex items-center gap-1.5 min-w-0">
                    <span :class="[
                      'h-2 w-2 rounded-full shrink-0',
                      isUserOnline(item.contact.id)
                        ? 'bg-emerald-500'
                        : 'bg-slate-400 dark:bg-slate-600',
                    ]" :title="isUserOnline(item.contact.id) ? 'Online' : 'Offline'"></span>
                    <div class="text-sm font-semibold text-slate-800 dark:text-slate-100 truncate">
                      {{ item.alias }}
                    </div>
                  </div>
                  <div class="text-[11px] text-slate-500 dark:text-slate-400 truncate mt-0.5">
                    {{ isUserOnline(item.contact.id) ? "Online" : "Offline" }} · @{{ item.contact.username }} ·
                    <span class="font-mono">#{{ item.contact.id }}</span>
                  </div>
                </div>
                <button type="button" @click="openDirectRoom(item.contact.id)"
                  class="text-xs px-2.5 py-1 rounded-md bg-blue-600 hover:bg-blue-700 text-white font-medium transition cursor-pointer shrink-0 whitespace-nowrap">
                  Conversar
                </button>
              </div>

              <div
                class="flex items-center justify-end gap-2 pt-1 border-t border-slate-200/70 dark:border-slate-700/70">
                <button type="button" @click="startEditContact(item)"
                  class="text-[11px] text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200 cursor-pointer shrink-0">
                  Editar nome
                </button>
                <button type="button" @click="deleteContact(item.contact.id)"
                  class="text-[11px] text-red-600 dark:text-red-400 hover:text-red-700 dark:hover:text-red-300 cursor-pointer shrink-0">
                  Excluir
                </button>
              </div>
            </template>
          </div>

          <p v-if="contacts.length === 0" class="text-xs text-slate-500 dark:text-slate-400 text-center py-6">
            Nenhum contato salvo ainda. Compartilhe seu ID ou adicione alguém acima.
          </p>
        </div>
      </template>
    </aside>

    <!-- Área principal de mensagens -->
    <section class="flex-1 min-w-0 flex flex-col bg-slate-50 dark:bg-slate-950/60 overflow-hidden">
      <template v-if="activeRoom">
        <header
          class="bg-white dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800 px-6 py-3.5 flex items-start justify-between gap-4 min-w-0">
          <div class="min-w-0 flex-1">
            <div class="flex items-center gap-2 min-w-0 flex-wrap">
              <h2 class="text-base font-semibold text-slate-800 dark:text-slate-100 truncate">
                <template v-if="!activeRoom.is_direct">
                  <span class="text-slate-400 dark:text-slate-500">#{{ activeRoom.id }}</span> —
                </template>
                {{ activeRoom.name }}
              </h2>
              <span v-if="activeRoom.is_direct"
                class="text-[10px] font-semibold uppercase tracking-wide px-2 py-0.5 rounded-full bg-indigo-100 dark:bg-indigo-900/70 text-indigo-700 dark:text-indigo-300 border border-indigo-200 dark:border-indigo-700 shrink-0">
                Conversa particular
              </span>
              <span v-if="activeRoom.is_direct && activeRoom.other_user" :class="[
                'inline-flex items-center gap-1.5 text-[11px] font-medium px-2 py-0.5 rounded-full shrink-0',
                isUserOnline(activeRoom.other_user.id)
                  ? 'bg-emerald-100 dark:bg-emerald-950/80 text-emerald-700 dark:text-emerald-300'
                  : 'bg-slate-100 dark:bg-slate-800 text-slate-500 dark:text-slate-400',
              ]">
                <span :class="[
                  'h-1.5 w-1.5 rounded-full',
                  isUserOnline(activeRoom.other_user.id)
                    ? 'bg-emerald-500'
                    : 'bg-slate-400 dark:bg-slate-500',
                ]"></span>
                {{ isUserOnline(activeRoom.other_user.id) ? "Online" : "Offline" }}
              </span>
            </div>

            <div v-if="activeRoom.is_direct && activeRoom.other_user"
              class="flex items-center gap-2 mt-1.5 flex-wrap min-w-0">
              <span
                class="text-[11px] font-mono bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 px-1.5 py-0.5 rounded shrink-0">
                Contato ID #{{ activeRoom.other_user.id }} (@{{ activeRoom.other_user.username }})
              </span>

              <button v-if="!showQuickAliasForm" type="button" @click="openQuickAliasEditor"
                class="text-[11px] text-blue-600 dark:text-blue-400 hover:underline cursor-pointer shrink-0">
                {{ findContactByUserId(activeRoom.other_user.id) ? "Renomear contato" : "Salvar como contato" }}
              </button>

              <form v-else @submit.prevent="saveQuickAlias" class="flex items-center gap-1.5 flex-wrap min-w-0">
                <input v-model="quickAliasInput" type="text" placeholder="Nome para o contato..."
                  class="w-40 max-w-full min-w-0 text-xs border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 rounded px-2 py-0.5 focus:outline-none focus:ring-1 focus:ring-blue-500" />
                <button type="submit"
                  class="text-[11px] px-2 py-0.5 rounded bg-blue-600 text-white hover:bg-blue-700 cursor-pointer shrink-0 whitespace-nowrap">
                  Salvar
                </button>
                <button type="button" @click="showQuickAliasForm = false"
                  class="text-[11px] px-1.5 py-0.5 rounded border border-slate-300 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 cursor-pointer shrink-0 whitespace-nowrap">
                  Cancelar
                </button>
              </form>
            </div>
          </div>

          <span :class="[
            'text-xs font-medium px-2.5 py-1 rounded-full shrink-0 whitespace-nowrap',
            wsStatus === 'conectado'
              ? 'bg-emerald-100 dark:bg-emerald-950/80 text-emerald-700 dark:text-emerald-300'
              : 'bg-amber-100 dark:bg-amber-950/80 text-amber-800 dark:text-amber-300',
          ]">
            WS: {{ wsStatus }}
          </span>
        </header>

        <div ref="messagesBox" class="flex-1 overflow-y-auto px-6 py-4 flex flex-col gap-2.5">
          <div v-for="msg in messages" :key="msg.id" :class="[
            'max-w-[70%] rounded-2xl px-3.5 py-2 text-sm shadow-2xs',
            isOwnMessage(msg)
              ? 'self-end bg-blue-600 text-white rounded-br-xs'
              : 'self-start bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 text-slate-800 dark:text-slate-100 rounded-bl-xs',
          ]">
            <div v-if="!isOwnMessage(msg)" class="text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-0.5">
              {{ msg.sender?.username }}
            </div>
            <div class="break-words">{{ msg.content }}</div>
          </div>
        </div>

        <div class="bg-white dark:bg-slate-900 border-t border-slate-200 dark:border-slate-800 flex flex-col">
          <p v-if="activeRoomTypingText"
            class="px-6 pt-2 text-xs italic text-slate-500 dark:text-slate-400">
            {{ activeRoomTypingText }}
          </p>

          <form @submit.prevent="sendMessage" class="px-6 py-3 flex gap-2 min-w-0">
            <input v-model="newMessage" @input="handleTypingInput" @keydown.enter.prevent="sendMessage" type="text"
              placeholder="Digite uma mensagem..."
              class="flex-1 min-w-0 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 px-3.5 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500" />
            <button type="submit"
              class="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium transition cursor-pointer shrink-0">
              Enviar
            </button>
          </form>
        </div>
      </template>

      <div v-else class="m-auto text-sm text-slate-500 dark:text-slate-400">
        Crie, entre pelo ID, abra uma conversa por Contato ou selecione uma sala para começar.
      </div>
    </section>
  </div>
</template>