import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import {
  onAuthStateChanged,
  signInWithPopup,
  GoogleAuthProvider,
  signOut,
  User as FirebaseUser,
  signInWithEmailAndPassword,
  signInWithPhoneNumber,
  RecaptchaVerifier,
  ConfirmationResult,
} from "firebase/auth";
import { ensureFirebaseAuth } from "@/lib/firebase";

type User = {
  email: string;
  uid: string;
  tenantId?: string;
};

type AuthContextValue = {
  user: User | null;
  loginWithGoogle: () => Promise<void>;
  loginWithEmailPassword: (email: string, password: string) => Promise<void>;
  startPhoneLogin: (phoneNumber: string) => Promise<void>;
  confirmPhoneCode: (code: string) => Promise<void>;
  isAwaitingSmsCode: boolean;
  logout: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider = ({ children }: { children: ReactNode }) => {
  const [user, setUser] = useState<User | null>(null);
  const [authReady, setAuthReady] = useState(false);
  const [confirmation, setConfirmation] = useState<ConfirmationResult | null>(null);

  useEffect(() => {
    const auth = ensureFirebaseAuth();
    if (!auth) {
      console.warn("[Auth] Firebase client not configured. Set VITE_FIREBASE_* env vars.");
      setAuthReady(true);
      return;
    }
    const unsub = onAuthStateChanged(auth, (fbUser: FirebaseUser | null) => {
      if (!fbUser) {
        setUser(null);
        localStorage.removeItem("auth_user");
        setAuthReady(true);
        return;
      }
      const tenantId = (fbUser as any).tenantId || (fbUser as any).tenant_id || undefined;
      const u = { email: fbUser.email || "", uid: fbUser.uid, tenantId };
      setUser(u);
      localStorage.setItem("auth_user", JSON.stringify(u));
      setAuthReady(true);
    });
    return () => unsub();
  }, []);

  useEffect(() => {
    const stored = localStorage.getItem("auth_user");
    if (stored) {
      setUser(JSON.parse(stored));
    }
  }, []);

  const loginWithGoogle = async () => {
    const auth = ensureFirebaseAuth();
    if (!auth) throw new Error("Firebase client not configured. Set VITE_FIREBASE_* variables.");
    const provider = new GoogleAuthProvider();
    await signInWithPopup(auth, provider);
  };

  const loginWithEmailPassword = async (email: string, password: string) => {
    const auth = ensureFirebaseAuth();
    if (!auth) throw new Error("Firebase client not configured. Set VITE_FIREBASE_* variables.");
    await signInWithEmailAndPassword(auth, email, password);
  };

  const startPhoneLogin = async (phoneNumber: string) => {
    const auth = ensureFirebaseAuth();
    if (!auth) throw new Error("Firebase client not configured. Set VITE_FIREBASE_* variables.");
    // Create a hidden/invisible reCAPTCHA; the container must exist in the DOM.
    const existing = (window as any).recaptchaVerifier as RecaptchaVerifier | undefined;
    const verifier =
      existing ||
      new RecaptchaVerifier(
        "recaptcha-container",
        {
          size: "invisible",
          callback: () => {},
        },
        auth
      );
    (window as any).recaptchaVerifier = verifier;
    const confirmationResult = await signInWithPhoneNumber(auth, phoneNumber, verifier);
    setConfirmation(confirmationResult);
  };

  const confirmPhoneCode = async (code: string) => {
    if (!confirmation) throw new Error("No SMS challenge in progress");
    await confirmation.confirm(code);
    setConfirmation(null);
  };

  const logout = async () => {
    const auth = ensureFirebaseAuth();
    if (auth) {
      await signOut(auth);
    }
    setUser(null);
    localStorage.removeItem("auth_user");
  };

  return (
    <AuthContext.Provider
      value={{
        user: authReady ? user : null,
        loginWithGoogle,
        loginWithEmailPassword,
        startPhoneLogin,
        confirmPhoneCode,
        isAwaitingSmsCode: !!confirmation,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
};
