<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import api from "../services/api";

const router = useRouter();
const mode = ref("login"); // "login" | "register"
const username = ref("");
const password = ref("");
const passwordConfirm = ref("");
const errorMsg = ref("");
const loading = ref(false);

const THEME_STORAGE_KEY = "theme_mode"; // "system" | "light" | "dark"
const themeMode = ref(localStorage.getItem(THEME_STORAGE_KEY) || "system");
let themeMediaQuery = null;
let themeMediaListener = null;

function resolveIsDark(m) {
  if (m === "dark") return true;
  if (m === "light") return false;
  return window.matchMedia?.("(prefers-color-scheme: dark)")?.matches ?? false;
}

function applyTheme(m) {
  document.documentElement.classList.toggle("dark", resolveIsDark(m));
}

function setTheme(m) {
  if (!["system", "light", "dark"].includes(m)) return;
  themeMode.value = m;
  localStorage.setItem(THEME_STORAGE_KEY, m);
  applyTheme(m);
}

function switchMode(newMode) {
  mode.value = newMode;
  errorMsg.value = "";
  password.value = "";
  passwordConfirm.value = "";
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

async function loginUser(user, pass) {
  const { data } = await api.post("/auth/token/", {
    username: user,
    password: pass,
  });
  localStorage.setItem("access_token", data.access);
  localStorage.setItem("refresh_token", data.refresh);
  localStorage.setItem("username", user);
  router.push("/chat");
}

async function handleSubmit() {
  errorMsg.value = "";
  const cleanUser = username.value.trim();

  if (mode.value === "register" && password.value !== passwordConfirm.value) {
    errorMsg.value = "As senhas não coincidem.";
    return;
  }

  loading.value = true;
  try {
    if (mode.value === "register") {
      await api.post("/auth/register/", {
        username: cleanUser,
        password: password.value,
        password_confirm: passwordConfirm.value,
      });
    }
    await loginUser(cleanUser, password.value);
  } catch (err) {
    const fallback =
      mode.value === "register"
        ? "Não foi possível criar a conta."
        : "Usuário ou senha inválidos.";
    errorMsg.value = extractApiError(err, fallback);
  } finally {
    loading.value = false;
  }
}

onMounted(() => {
  applyTheme(themeMode.value);

  if (window.matchMedia) {
    themeMediaQuery = window.matchMedia("(prefers-color-scheme: dark)");
    themeMediaListener = () => {
      if (themeMode.value === "system") applyTheme("system");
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

    <!-- Card de Login / Cadastro -->
    <div class="w-full max-w-sm bg-white dark:bg-slate-900 rounded-xl shadow-sm border border-slate-200 dark:border-slate-800 p-6">
      <div class="grid grid-cols-2 gap-1 bg-slate-100 dark:bg-slate-800 p-1 rounded-lg mb-5">
        <button
          type="button"
          @click="switchMode('login')"
          :class="[
            'py-1.5 text-xs font-medium rounded-md transition cursor-pointer',
            mode === 'login'
              ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-2xs'
              : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200',
          ]"
        >
          Entrar
        </button>
        <button
          type="button"
          @click="switchMode('register')"
          :class="[
            'py-1.5 text-xs font-medium rounded-md transition cursor-pointer',
            mode === 'register'
              ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-2xs'
              : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200',
          ]"
        >
          Criar conta
        </button>
      </div>

      <h1 class="text-2xl font-bold text-slate-800 dark:text-slate-100 mb-1">
        {{ mode === "login" ? "Entrar no Web Chat" : "Criar nova conta" }}
      </h1>
      <p class="text-sm text-slate-500 dark:text-slate-400 mb-5">
        {{
          mode === "login"
            ? "Acesse sua conta para conversar em tempo real."
            : "Escolha um usuário e uma senha para começar."
        }}
      </p>

      <form @submit.prevent="handleSubmit" class="flex flex-col gap-3">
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
          :placeholder="mode === 'register' ? 'Senha (mín. 6 caracteres)' : 'Senha'"
          :minlength="mode === 'register' ? 6 : undefined"
          required
          class="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm text-slate-800 dark:text-slate-100 placeholder:text-slate-400 dark:placeholder:text-slate-500 focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
        <input
          v-if="mode === 'register'"
          v-model="passwordConfirm"
          type="password"
          placeholder="Confirmar senha"
          minlength="6"
          required
          class="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-3 py-2 text-sm text-slate-800 dark:text-slate-100 placeholder:text-slate-400 dark:placeholder:text-slate-500 focus:outline-none focus:ring-2 focus:ring-blue-500"
        />

        <button
          type="submit"
          :disabled="loading"
          class="mt-1 w-full rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white font-medium py-2 text-sm transition cursor-pointer"
        >
          {{
            loading
              ? mode === "register"
                ? "Criando conta..."
                : "Entrando..."
              : mode === "register"
                ? "Criar conta e entrar"
                : "Entrar"
          }}
        </button>

        <p v-if="errorMsg" class="text-sm text-red-600 dark:text-red-400 mt-1">
          {{ errorMsg }}
        </p>
      </form>
    </div>
  </main>
</template>