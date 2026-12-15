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
  <main style="max-width: 380px; margin: 4rem auto; font-family: sans-serif;">
    <h1>Entrar no Web Chat</h1>
    <form @submit.prevent="handleLogin" style="display: flex; flex-direction: column; gap: 0.75rem;">
      <input
        v-model="username"
        type="text"
        placeholder="Usuário"
        required
        style="padding: 0.6rem;"
      />
      <input
        v-model="password"
        type="password"
        placeholder="Senha"
        required
        style="padding: 0.6rem;"
      />
      <button type="submit" :disabled="loading" style="padding: 0.65rem; cursor: pointer;">
        {{ loading ? "Entrando..." : "Entrar" }}
      </button>
      <p v-if="errorMsg" style="color: #c62828; margin: 0;">{{ errorMsg }}</p>
    </form>
  </main>
</template>