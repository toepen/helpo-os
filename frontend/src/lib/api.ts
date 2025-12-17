import axios from "axios";
import { ensureFirebaseAuth } from "./firebase";

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "http://localhost:8000",
  timeout: 10000,
});

api.interceptors.request.use(async (config) => {
  const auth = ensureFirebaseAuth();
  const user = auth?.currentUser;
  if (!user) return config;

  const token = await user.getIdToken();
  config.headers = config.headers || {};
  (config.headers as any).Authorization = `Bearer ${token}`;
  return config;
});
