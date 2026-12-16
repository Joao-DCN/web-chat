import axios from "axios";

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "http://localhost:8000/api",
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("access_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config;
    const refreshToken = localStorage.getItem("refresh_token");

    if (
      error.response?.status === 401 &&
      refreshToken &&
      !originalRequest._retry &&
      !originalRequest.url.includes("/auth/token/")
    ) {
      originalRequest._retry = true;
      try {
        const res = await axios.post(
          `${api.defaults.baseURL}/auth/token/refresh/`,
          { refresh: refreshToken }
        );
        localStorage.setItem("access_token", res.data.access);
        originalRequest.headers.Authorization = `Bearer ${res.data.access}`;
        return api(originalRequest);
      } catch {
        localStorage.removeItem("access_token");
        localStorage.removeItem("refresh_token");
        localStorage.removeItem("username");
        window.location.href = "/login";
      }
    }
    return Promise.reject(error);
  }
);

export async function getValidAccessToken() {
  const accessToken = localStorage.getItem("access_token");
  const refreshToken = localStorage.getItem("refresh_token");

  if (!accessToken) return "";

  try {
    const payload = JSON.parse(atob(accessToken.split(".")[1]));
    const nowSec = Math.floor(Date.now() / 1000);

    // Se o token já expirou ou falta menos de 60s para expirar, renova usando o refresh_token
    if (payload.exp && payload.exp - nowSec < 60 && refreshToken) {
      const res = await axios.post(
        `${api.defaults.baseURL}/auth/token/refresh/`,
        { refresh: refreshToken }
      );
      localStorage.setItem("access_token", res.data.access);
      return res.data.access;
    }
  } catch {
    // Caso o token seja inválido ou o refresh falhe, tenta seguir ou limpa se necessário
  }

  return accessToken;
}

export async function getWsUrl(roomId) {
  const baseWs = import.meta.env.VITE_WS_URL || "ws://localhost:8000/ws";
  const token = await getValidAccessToken();
  return `${baseWs}/chat/${roomId}/?token=${encodeURIComponent(token)}`;
}

export default api;