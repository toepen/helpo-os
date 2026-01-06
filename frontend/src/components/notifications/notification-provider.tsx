import { useEffect, useMemo, useState } from "react";
import { ensureFirebaseAuth } from "@/lib/firebase";
import { QuickReplyToast } from "./quick-reply-toast";
import { useTenantSettings } from "@/hooks/use-tenant-settings";
import { useAuth } from "@/hooks/use-auth";

type ToastItem = {
  id: string;
  conversationId: string;
  title: string;
  message: string;
};

const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

export const NotificationProvider = () => {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const { data: settings } = useTenantSettings();
  const { user } = useAuth();
  const inboxEnabled = settings?.feature_flags?.inbox !== false;

  const addToast = (toast: ToastItem) => {
    setToasts((prev) => [toast, ...prev].slice(0, 4));
  };

  const removeToast = (id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  };

  const handleEvent = (payload: any) => {
    if (!payload) return;
    window.dispatchEvent(new CustomEvent("inbox:event", { detail: payload }));
    if (payload.type !== "message.new") return;
    const message = payload.message || {};
    if (message.sender_type !== "USER") return;
    const toastId = `${payload.conversation_id}-${Date.now()}`;
    addToast({
      id: toastId,
      conversationId: payload.conversation_id,
      title: message.display_name || payload.external_id || "Neue Nachricht",
      message: message.content || "",
    });
  };

  const tokenPromise = useMemo(async () => {
    const auth = ensureFirebaseAuth();
    const user = auth?.currentUser;
    if (!user) return null;
    return await user.getIdToken();
  }, []);

  useEffect(() => {
    if (!inboxEnabled) return;
    let source: EventSource | null = null;
    let active = true;
    tokenPromise
      .then((token) => {
        if (!token || !active) return;
        const tenantId = user?.tenantId || "";
        const tenantParam = tenantId ? `&tenant_id=${encodeURIComponent(tenantId)}` : "";
        source = new EventSource(`${API_BASE}/api/inbox/stream?token=${token}${tenantParam}`);
        source.onmessage = (event) => {
          try {
            handleEvent(JSON.parse(event.data));
          } catch {
            return;
          }
        };
      })
      .catch(() => {});
    return () => {
      active = false;
      if (source) source.close();
    };
  }, [tokenPromise, inboxEnabled, user?.tenantId]);

  if (!inboxEnabled || !toasts.length) return null;

  return (
    <div className="fixed right-6 top-6 z-50 flex flex-col gap-3">
      {toasts.map((toast) => (
        <QuickReplyToast
          key={toast.id}
          id={toast.id}
          conversationId={toast.conversationId}
          title={toast.title}
          message={toast.message}
          onClose={removeToast}
          onSent={() => {}}
        />
      ))}
    </div>
  );
};
