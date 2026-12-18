<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import api from "../services/api";

const router = useRouter();
const username = ref("");
const password = ref("");
const errorMsg = ref("");
const loading = ref(false);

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

async function handleLogin() {
  errorMsg.value = "";
  loading.value = true;
  try {
    const { data } = await api.post("/auth/token/", {
      username: username.value.trim(),
      password: password.value,
    });
    localStorage.setItem("access_token", data.access);
    localStorage.setItem("refresh_token", data.refresh);
    localStorage.setItem("username", username.value.trim());
    router.push("/chat");
  } catch {
    errorMsg.value = "Usuário ou senha inválidos.";
  } finally {
    loading.value = false;
  }
}

onMounted(() => {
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
});

onBeforeUnmount(() => {
  if (themeMediaQuery && themeMediaListener) {
    themeMediaQuery.removeEventListener("change", themeMediaListener);
    themeMediaQuery = null;
    themeMediaListener = null;
  }
});
</script>

<template>
  <main class="min-h-screen bg-slate-100 dark:bg-slate-950 flex flex-col items-center justify-center p-4 transition-colors">
    <!-- Seletor de tema -->
    <div class="w-full max-w-sm flex justify-end mb-3">
      <div class="grid grid-cols-3 gap-0.5 bg-white dark:bg-slate-900 p-0.5 rounded-lg border border-slate-200 dark:border-slate-800 shadow-2xs">
        <button
          type="button"
          @click="setTheme('system')"
          :class="[
            'px-2.5 py-1 text-[11px] font-medium rounded-md transition cursor-pointer',
            themeMode === 'system'
              ? 'bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-slate-100'
              : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200',
          ]"
        >
          Auto
        </button>
        <button
          type="button"
          @click="setTheme('light')"
          :class="[
            'px-2.5 py-1 text-[11px] font-medium rounded-md transition cursor-pointer',
            themeMode === 'light'
              ? 'bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-slate-100'
              : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200',
          ]"
        >
          Claro
        </button>
        <button
          type="button"
          @click="setTheme('dark')"
          :class="[
            'px-2.5 py-1 text-[11px] font-medium rounded-md transition cursor-pointer',
            themeMode === 'dark'
              ? 'bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-slate-100'
              : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200',
          ]"
        >
          Escuro
        </button>
      </div>
    </div>

    <!-- Card de Login -->
    <div class="w-full max-w-sm bg-white dark:bg-slate-900 rounded-xl shadow-sm border border-slate-200 dark:border-slate-800 p-6">
      <h1 class="text-2xl font-bold text-slate-800 dark:text-slate-100 mb-1">Entrar no Web Chat</h1>
      <p class="text-sm text-slate-500 dark:text-slate-400 mb-5">Acesse sua conta para conversar em tempo real.</p>

      <form @submit.prevent="handleLogin" class="flex flex-col gap-3">
        <input
          v-model="username"
          type="text"
          placeholder="Usuário"
          required
          class="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm text-slate-800 dark:text-slate-100 placeholder:text-slate-400 dark:placeholder:text-slate-500 focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
        <input
          v-model="password"
          type="password"
          placeholder="Senha"
          required
          class="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm text-slate-800 dark:text-slate-100 placeholder:text-slate-400 dark:placeholder:text-slate-500 focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
        <button
          type="submit"
          :disabled="loading"
          class="mt-1 w-full rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white font-medium py-2 text-sm transition cursor-pointer"
        >
          {{ loading ? "Entrando..." : "Entrar" }}
        </button>

        <p v-if="errorMsg" class="text-sm text-red-600 dark:text-red-400 mt-1">
          {{ errorMsg }}
        </p>
      </form>
    </div>
  </main>
</template>