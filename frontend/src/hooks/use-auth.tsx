import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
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
import { api } from "@/lib/api";

type User = {
  email: string;
  uid: string;
  tenantId?: string;
  tenantName?: string | null;
  role?: string;
  businessType?: string | null;
  tenants?: {
    tenantId: string;
    tenantName: string;
    role: string;
    businessType?: string | null;
  }[];
};

type AuthContextValue = {
  user: User | null;
  isLoading: boolean;
  needsOnboarding: boolean;
  refreshUser: () => Promise<void>;
  loginWithGoogle: () => Promise<void>;
  loginWithEmailPassword: (email: string, password: string) => Promise<void>;
  startPhoneLogin: (phoneNumber: string) => Promise<void>;
  confirmPhoneCode: (code: string) => Promise<void>;
  isAwaitingSmsCode: boolean;
  logout: () => Promise<void>;
  switchTenant: (tenantId: string) => void;
  isSwitchingTenant: boolean;
  switchingTenantName?: string | null;
};

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider = ({ children }: { children: ReactNode }) => {
  const [user, setUser] = useState<User | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [needsOnboarding, setNeedsOnboarding] = useState(false);
  const [confirmation, setConfirmation] = useState<ConfirmationResult | null>(null);
  const [isSwitchingTenant, setIsSwitchingTenant] = useState(false);
  const [switchingTenantName, setSwitchingTenantName] = useState<string | null>(null);
  const queryClient = useQueryClient();

  useEffect(() => {
    const stored = localStorage.getItem("auth_user");
    if (stored) {
      setUser(JSON.parse(stored));
    }
  }, []);

  const loadBackendUser = async (fbUser: FirebaseUser | null) => {
    if (!fbUser) {
      setUser(null);
      setNeedsOnboarding(false);
      setIsLoading(false);
      localStorage.removeItem("auth_user");
      return;
    }
    try {
      const resp = await api.get("/api/auth/tenants");
      const tenants = (resp.data?.tenants || []) as {
        tenant_id: string;
        tenant_name: string;
        role: string;
        business_type?: string | null;
      }[];
      if (!tenants.length) {
        setNeedsOnboarding(true);
        const fallback: User = { email: fbUser.email || "", uid: fbUser.uid };
        setUser(fallback);
        localStorage.setItem("auth_user", JSON.stringify(fallback));
        return;
      }
      const stored = localStorage.getItem("auth_user");
      let storedTenant: string | null = null;
      if (stored) {
        try {
          storedTenant = JSON.parse(stored)?.tenantId || null;
        } catch {
          storedTenant = null;
        }
      }
      const activeTenant =
        tenants.find((tenant) => tenant.tenant_id === storedTenant) || tenants[0];
      const enriched: User = {
        email: fbUser.email || "",
        uid: fbUser.uid,
        tenantId: activeTenant.tenant_id,
        tenantName: activeTenant.tenant_name ?? null,
        role: activeTenant.role,
        businessType: activeTenant.business_type ?? null,
        tenants: tenants.map((tenant) => ({
          tenantId: tenant.tenant_id,
          tenantName: tenant.tenant_name,
          role: tenant.role,
          businessType: tenant.business_type ?? null,
        })),
      };
      setUser(enriched);
      setNeedsOnboarding(false);
      localStorage.setItem("auth_user", JSON.stringify(enriched));
    } catch (err: any) {
      // If user is authenticated in Firebase but not provisioned in DB, mark onboarding
      setNeedsOnboarding(true);
      const fallback: User = { email: fbUser.email || "", uid: fbUser.uid };
      setUser(fallback);
      localStorage.setItem("auth_user", JSON.stringify(fallback));
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    const auth = ensureFirebaseAuth();
    if (!auth) {
      console.warn("[Auth] Firebase client not configured. Set VITE_FIREBASE_* env vars.");
      setIsLoading(false);
      return;
    }
    const unsub = onAuthStateChanged(auth, (fbUser: FirebaseUser | null) => {
      setIsLoading(true);
      loadBackendUser(fbUser);
    });
    return () => unsub();
  }, []);

  const refreshUser = async () => {
    const auth = ensureFirebaseAuth();
    await auth?.currentUser?.getIdToken(true);
    await loadBackendUser(auth?.currentUser || null);
  };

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

  const switchTenant = (tenantId: string) => {
    setUser((current) => {
      if (!current?.tenants?.length) return current;
      const nextTenant = current.tenants.find((tenant) => tenant.tenantId === tenantId);
      if (!nextTenant) return current;
      setIsSwitchingTenant(true);
      setSwitchingTenantName(nextTenant.tenantName || null);
      const updated: User = {
        ...current,
        tenantId: nextTenant.tenantId,
        tenantName: nextTenant.tenantName ?? null,
        role: nextTenant.role,
        businessType: nextTenant.businessType ?? null,
      };
      localStorage.setItem("auth_user", JSON.stringify(updated));
      queryClient.cancelQueries();
      queryClient.clear();
      window.setTimeout(() => {
        setIsSwitchingTenant(false);
        setSwitchingTenantName(null);
      }, 800);
      return updated;
    });
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        isLoading,
        needsOnboarding,
        refreshUser,
        loginWithGoogle,
        loginWithEmailPassword,
        startPhoneLogin,
        confirmPhoneCode,
        isAwaitingSmsCode: !!confirmation,
        logout,
        switchTenant,
        isSwitchingTenant,
        switchingTenantName,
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
