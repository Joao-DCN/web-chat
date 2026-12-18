import { createApp } from "vue";
import App from "./App.vue";
import router from "./router";
import "./style.css";

const THEME_STORAGE_KEY = "theme_mode"; // "system" | "light" | "dark"
const savedTheme = localStorage.getItem(THEME_STORAGE_KEY) || "system";

function resolveIsDark(mode) {
  if (mode === "dark") return true;
  if (mode === "light") return false;
  return window.matchMedia?.("(prefers-color-scheme: dark)")?.matches ?? false;
}

document.documentElement.classList.toggle("dark", resolveIsDark(savedTheme));

createApp(App).use(router).mount("#app");