<script setup>
import { ref } from "vue";
import { useRouter } from "vue-router";
import api from "../services/api";

const router = useRouter();
const username = ref("");
const password = ref("");
const errorMsg = ref("");
const loading = ref(false);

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
</script>

<template>
  <main class="min-h-screen bg-slate-100 flex items-center justify-center p-4">
    <div class="w-full max-w-sm bg-white rounded-xl shadow-sm border border-slate-200 p-6">
      <h1 class="text-2xl font-bold text-slate-800 mb-1">Entrar no Web Chat</h1>
      <p class="text-sm text-slate-500 mb-5">Acesse sua conta para conversar em tempo real.</p>

      <form @submit.prevent="handleLogin" class="flex flex-col gap-3">
        <input
          v-model="username"
          type="text"
          placeholder="Usuário"
          required
          class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
        <input
          v-model="password"
          type="password"
          placeholder="Senha"
          required
          class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
        <button
          type="submit"
          :disabled="loading"
          class="mt-1 w-full rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-60 text-white font-medium py-2 text-sm transition cursor-pointer"
        >
          {{ loading ? "Entrando..." : "Entrar" }}
        </button>

        <p v-if="errorMsg" class="text-sm text-red-600 mt-1">
          {{ errorMsg }}
        </p>
      </form>
    </div>
  </main>
</template>