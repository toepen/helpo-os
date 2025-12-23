import { useState } from "react";
import { X } from "lucide-react";
import { api } from "@/lib/api";

type QuickReplyToastProps = {
  id: string;
  conversationId: string;
  title: string;
  message: string;
  onClose: (id: string) => void;
  onSent: () => void;
};

export const QuickReplyToast = ({
  id,
  conversationId,
  title,
  message,
  onClose,
  onSent,
}: QuickReplyToastProps) => {
  const [value, setValue] = useState("");
  const [sending, setSending] = useState(false);

  const handleSend = async () => {
    if (!value.trim()) return;
    setSending(true);
    try {
      await api.post(`/api/inbox/conversations/${conversationId}/send`, { text: value.trim() });
      onSent();
      onClose(id);
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="w-80 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-lg">
      <div className="flex items-start justify-between gap-3 border-b border-slate-200 p-3">
        <div>
          <div className="text-sm font-semibold text-slate-900">{title}</div>
          <div className="mt-1 text-xs text-slate-500 line-clamp-2">{message}</div>
        </div>
        <button type="button" className="text-slate-400 hover:text-slate-600" onClick={() => onClose(id)}>
          <X className="h-4 w-4" />
        </button>
      </div>
      <div className="flex items-center gap-2 bg-slate-50 p-2">
        <input
          value={value}
          onChange={(event) => setValue(event.target.value)}
          placeholder="Kurz antworten..."
          className="flex-1 bg-transparent text-sm outline-none placeholder:text-slate-400"
          onKeyDown={(event) => {
            if (event.key === "Enter") handleSend();
          }}
        />
        <button
          type="button"
          onClick={handleSend}
          disabled={sending || !value.trim()}
          className="rounded-full bg-slate-900 px-3 py-1 text-xs font-semibold text-white disabled:opacity-50"
        >
          Senden
        </button>
      </div>
    </div>
  );
};
