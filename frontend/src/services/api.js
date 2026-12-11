import axios from "axios";

const TOKEN_KEY = "researchpilot_token";

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (token) => localStorage.setItem(TOKEN_KEY, token),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

// VITE_API_URL is only needed when the API lives on another origin.
// By default requests go to /api on the same origin (Vite proxy / nginx).
const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "",
  timeout: 30000,
});

api.interceptors.request.use((config) => {
  const token = tokenStore.get();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const url = error.config?.url || "";
    if (error.response?.status === 401 && !url.includes("/api/auth/")) {
      tokenStore.clear();
      if (window.location.pathname !== "/login") window.location.assign("/login");
    }
    return Promise.reject(error);
  },
);

/** Turn any Axios error into a message that can be shown to the user. */
export function getErrorMessage(error, fallback = "Something went wrong. Please try again.") {
  if (error?.response) {
    const detail = error.response.data?.detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) return detail.map((d) => d.msg).join("; ");
    if (error.response.status >= 500) return "The server had a problem. Please try again in a moment.";
  } else if (error?.request) {
    return "Cannot reach the ResearchPilot server. Is the backend running?";
  }
  return fallback;
}

export default api;
