import { getApp, getApps, initializeApp } from "firebase/app";
import { getAuth, onAuthStateChanged, type Auth, type User } from "firebase/auth";

const firebaseConfig = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY,
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN,
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID,
};

const hasValidConfig = Object.values(firebaseConfig).every(Boolean);

export const ensureFirebaseAuth = (): Auth | null => {
  if (!hasValidConfig) {
    console.warn("[Firebase] Missing client config. Set VITE_FIREBASE_* env vars.");
    return null;
  }

  if (!getApps().length) {
    initializeApp(firebaseConfig);
  } else {
    // Make sure we reuse the existing app when present
    getApp();
  }

  return getAuth();
};

let authReadyPromise: Promise<User | null> | null = null;

export const waitForFirebaseUser = async (): Promise<User | null> => {
  const auth = ensureFirebaseAuth();
  if (!auth) return null;
  if (auth.currentUser) return auth.currentUser;
  if (!authReadyPromise) {
    authReadyPromise = new Promise((resolve) => {
      const unsub = onAuthStateChanged(auth, (user) => {
        unsub();
        resolve(user);
      });
    });
  }
  return authReadyPromise;
};
