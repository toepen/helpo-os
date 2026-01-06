import axios from "axios";
import { ensureFirebaseAuth, waitForFirebaseUser } from "./firebase";

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "http://localhost:8000",
  timeout: 10000,
});

api.interceptors.request.use(async (config) => {
  const auth = ensureFirebaseAuth();
  const user = auth?.currentUser || (await waitForFirebaseUser());
  if (!user) return config;

  const token = await user.getIdToken();
  config.headers = config.headers || {};
  (config.headers as any).Authorization = `Bearer ${token}`;
  const stored = localStorage.getItem("auth_user");
  if (stored) {
    try {
      const parsed = JSON.parse(stored);
      if (parsed?.tenantId) {
        (config.headers as any)["X-Tenant-ID"] = parsed.tenantId;
      }
    } catch {
      // ignore localStorage parse errors
    }
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const auth = ensureFirebaseAuth();
    const user = auth?.currentUser;
    const original = error?.config;
    if (error?.response?.status === 401 && user && original && !original.__retried) {
      original.__retried = true;
      const freshToken = await user.getIdToken(true);
      original.headers = original.headers || {};
      original.headers.Authorization = `Bearer ${freshToken}`;
      return api(original);
    }
    return Promise.reject(error);
  },
);
