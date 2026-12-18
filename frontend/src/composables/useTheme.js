import { onBeforeUnmount, onMounted, ref } from "vue";

const STORAGE_KEY = "theme_mode"; // "system" | "light" | "dark"
const themeMode = ref(localStorage.getItem(STORAGE_KEY) || "system");

let mediaQuery = null;
let mediaListener = null;

function resolveIsDark(mode) {
  if (mode === "dark") return true;
  if (mode === "light") return false;
  return window.matchMedia?.("(prefers-color-scheme: dark)")?.matches ?? false;
}

function applyTheme(mode) {
  const isDark = resolveIsDark(mode);
  document.documentElement.classList.toggle("dark", isDark);
}

function setTheme(mode) {
  if (!["system", "light", "dark"].includes(mode)) return;
  themeMode.value = mode;
  localStorage.setItem(STORAGE_KEY, mode);
  applyTheme(mode);
}

export function useTheme() {
  onMounted(() => {
    applyTheme(themeMode.value);

    if (window.matchMedia && !mediaQuery) {
      mediaQuery = window.matchMedia("(prefers-color-scheme: dark)");
      mediaListener = () => {
        if (themeMode.value === "system") {
          applyTheme("system");
        }
      };
      mediaQuery.addEventListener("change", mediaListener);
    }
  });

  onBeforeUnmount(() => {
    if (mediaQuery && mediaListener) {
      mediaQuery.removeEventListener("change", mediaListener);
      mediaQuery = null;
      mediaListener = null;
    }
  });

  return {
    themeMode,
    setTheme,
  };
}