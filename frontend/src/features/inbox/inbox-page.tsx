import { useEffect, useMemo, useRef, useState } from "react";
import { Bot, Mail, MessageCircle, User } from "lucide-react";
import { api } from "@/lib/api";
import { PageToolbar } from "@/components/layout/page-toolbar";
import { cn } from "@/lib/utils";
import { Textarea } from "@/components/ui/textarea";
import { Input } from "@/components/ui/input";

type InboxConversation = {
  id: string;
  channel: string;
  external_id: string;
  display_name?: string | null;
  mode: "AI" | "HUMAN";
  unread_count?: number | null;
  last_message_at?: string | null;
  last_message?: { content?: string | null; sender_type?: string | null; created_at?: string | null };
};

type InboxMessage = {
  id: number;
  content: string;
  sender_type?: string | null;
  direction?: string | null;
  created_at: string;
  delivery_status?: string | null;
  delivery_status_at?: string | null;
  delivery_error_title?: string | null;
  entities?: { type: string; value?: string | null; masked_value?: string | null }[];
};

export const InboxPage = () => {
  const [conversations, setConversations] = useState<InboxConversation[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<InboxMessage[]>([]);
  const [input, setInput] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [faqDraft, setFaqDraft] = useState<{ question: string; answer: string } | null>(null);
  const [faqSaving, setFaqSaving] = useState(false);
  const [faqError, setFaqError] = useState("");
  const [filter, setFilter] = useState<"all" | "attention" | "human" | "new">("all");
  const scrollRef = useRef<HTMLDivElement | null>(null);

  const activeConversation = useMemo(
    () => conversations.find((c) => c.id === activeId) || null,
    [conversations, activeId],
  );

  const loadConversations = async () => {
    const res = await api.get("/api/inbox/conversations");
    const list = res.data.conversations || [];
    setConversations(list);
    if (!activeId && list.length) {
      setActiveId(list[0].id);
    }
  };

  const loadMessages = async (conversationId: string) => {
    const res = await api.get(`/api/inbox/conversations/${conversationId}/messages`);
    setMessages(res.data.messages || []);
    setConversations((prev) =>
      prev.map((item) => (item.id === conversationId ? { ...item, unread_count: 0 } : item)),
    );
  };

  useEffect(() => {
    loadConversations();
  }, []);

  useEffect(() => {
    if (!activeId) return;
    loadMessages(activeId);
  }, [activeId]);

  useEffect(() => {
    const handler = (event: Event) => {
      const detail = (event as CustomEvent).detail;
      if (!detail) return;
      if (detail.type === "message.new") {
        setConversations((prev) => {
          const existing = prev.find((c) => c.id === detail.conversation_id);
          const last_message = detail.message
            ? {
                content: detail.message.content,
                sender_type: detail.message.sender_type,
                created_at: detail.message.created_at,
              }
            : undefined;
          if (!existing) {
          return [
              {
                id: detail.conversation_id,
                channel: detail.channel,
                external_id: detail.external_id,
                display_name: detail.message?.display_name ?? null,
                mode: "AI",
                unread_count: detail.message?.sender_type === "USER" ? 1 : 0,
                last_message_at: detail.message?.created_at ?? null,
                last_message,
              },
              ...prev,
            ];
          }
          return prev.map((item) =>
            item.id === detail.conversation_id
              ? {
                  ...item,
                  last_message,
                  last_message_at: detail.message?.created_at ?? item.last_message_at,
                  unread_count:
                    detail.message?.sender_type === "USER" && detail.conversation_id !== activeId
                      ? (item.unread_count || 0) + 1
                      : detail.conversation_id === activeId
                        ? 0
                        : item.unread_count || 0,
                }
              : item,
          );
        });
        if (detail.conversation_id === activeId && detail.message) {
          setMessages((prev) => [
            ...prev,
            {
              id: detail.message.id || Date.now(),
              content: detail.message.content || "",
              sender_type: detail.message.sender_type,
              direction: detail.message.direction,
              created_at: detail.message.created_at,
              entities: detail.message.entities || [],
              delivery_status: detail.message.delivery_status || null,
              delivery_status_at: detail.message.delivery_status_at || null,
            },
          ]);
        }
      }
      if (detail.type === "message.status") {
        setMessages((prev) =>
          prev.map((msg) =>
            msg.id === detail.message_id
              ? {
                  ...msg,
                  delivery_status: detail.status,
                  delivery_status_at: detail.status_at,
                  delivery_error_title: detail.error_title || null,
                }
              : msg,
          ),
        );
      }
      if (detail.type === "conversation.mode") {
        setConversations((prev) =>
          prev.map((item) =>
            item.id === detail.conversation_id ? { ...item, mode: detail.mode } : item,
          ),
        );
      }
    };
    window.addEventListener("inbox:event", handler as EventListener);
    return () => window.removeEventListener("inbox:event", handler as EventListener);
  }, [activeId]);

  useEffect(() => {
    if (!scrollRef.current) return;
    scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
  }, [messages]);

  const toggleMode = async () => {
    if (!activeConversation) return;
    const next = activeConversation.mode === "AI" ? "HUMAN" : "AI";
    await api.post(`/api/inbox/conversations/${activeConversation.id}/mode`, { mode: next });
    setConversations((prev) =>
      prev.map((c) => (c.id === activeConversation.id ? { ...c, mode: next } : c)),
    );
  };

  const sendMessage = async () => {
    if (!activeConversation || !input.trim()) return;
    setIsSending(true);
    try {
      const lastUser = getPreviousUserMessage(messages.length);
      await api.post(`/api/inbox/conversations/${activeConversation.id}/send`, { text: input.trim() });
      if (!faqDraft && lastUser && input.trim().length > 6 && activeConversation.mode === "HUMAN") {
        setFaqDraft({ question: lastUser, answer: input.trim() });
        setFaqError("");
      }
      setInput("");
    } finally {
      setIsSending(false);
    }
  };

  const getPreviousUserMessage = (index: number) => {
    for (let i = index - 1; i >= 0; i -= 1) {
      if (messages[i]?.sender_type === "USER") return messages[i]?.content || "";
    }
    return "";
  };

  const saveFaq = async () => {
    if (!faqDraft?.question.trim() || !faqDraft.answer.trim()) {
      setFaqError("Bitte Frage und Antwort ausfüllen.");
      return;
    }
    setFaqSaving(true);
    try {
      await api.post("/api/faq", {
        question: faqDraft.question.trim(),
        answer: faqDraft.answer.trim(),
      });
      setFaqDraft(null);
      setFaqError("");
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      setFaqError(detail || "Eintrag konnte nicht gespeichert werden.");
    } finally {
      setFaqSaving(false);
    }
  };

  const counts = useMemo(() => {
    const attention = conversations.filter(
      (c) => c.mode === "HUMAN" || (c.unread_count || 0) > 0,
    ).length;
    const human = conversations.filter((c) => c.mode === "HUMAN").length;
    const fresh = conversations.filter((c) => (c.unread_count || 0) > 0).length;
    return { attention, human, fresh, total: conversations.length };
  }, [conversations]);

  const filtered = useMemo(() => {
    if (filter === "attention") {
      return conversations.filter(
        (c) => c.mode === "HUMAN" || (c.unread_count || 0) > 0,
      );
    }
    if (filter === "human") {
      return conversations.filter((c) => c.mode === "HUMAN");
    }
    if (filter === "new") {
      return conversations.filter((c) => (c.unread_count || 0) > 0);
    }
    return conversations;
  }, [conversations, filter]);

  const formatTimestamp = (value?: string | null) => {
    if (!value) return "";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "";
    const now = new Date();
    const sameDay = date.toDateString() === now.toDateString();
    if (sameDay) {
      return date.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
    }
    return date.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit" });
  };

  const getChannelIcon = (channel?: string | null) => {
    const key = (channel || "").toUpperCase();
    if (key.includes("EMAIL")) return Mail;
    if (key.includes("SMS")) return MessageCircle;
    return MessageCircle;
  };

  const getChannelTint = (channel?: string | null) => {
    const key = (channel || "").toUpperCase();
    if (key.includes("EMAIL")) return "text-slate-400";
    if (key.includes("SMS")) return "text-slate-400";
    return "text-[color:var(--accent-600)]";
  };

  return (
    <div className="space-y-4">
      <PageToolbar title="Posteingang" subtitle="Alle Gespräche und Handover auf einen Blick." />
      <div className="flex min-h-[70vh] gap-4">
        <aside className="w-80 shrink-0 rounded-2xl border border-slate-200 bg-white p-3 shadow-sm">
        <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-700">
          <MessageCircle className="h-4 w-4" /> Posteingang
        </div>
        <div className="mb-3 grid grid-cols-2 gap-2 text-xs">
          <button
            type="button"
            onClick={() => setFilter("all")}
            className={cn(
              "w-full rounded-full border px-3 py-1 text-left",
              filter === "all"
                ? "border-[color:var(--accent-600)] bg-[color:var(--accent-50)] text-[color:var(--accent-700)]"
                : "border-slate-200 text-slate-600 hover:border-slate-300",
            )}
          >
            <span className="inline-flex items-center gap-2">
              <Mail className="h-4 w-4" />
              Alle ({counts.total})
            </span>
          </button>
          <button
            type="button"
            onClick={() => setFilter("attention")}
            className={cn(
              "w-full rounded-full border px-3 py-1 text-left",
              filter === "attention"
                ? "border-[color:var(--accent-600)] bg-[color:var(--accent-50)] text-[color:var(--accent-700)]"
                : "border-slate-200 text-slate-600 hover:border-slate-300",
            )}
          >
            <span className="inline-flex items-center gap-2">
              <MessageCircle className="h-4 w-4" />
              Bedarf ({counts.attention})
            </span>
          </button>
          <button
            type="button"
            onClick={() => setFilter("human")}
            className={cn(
              "w-full rounded-full border px-3 py-1 text-left",
              filter === "human"
                ? "border-[color:var(--accent-600)] bg-[color:var(--accent-50)] text-[color:var(--accent-700)]"
                : "border-slate-200 text-slate-600 hover:border-slate-300",
            )}
          >
            <span className="inline-flex items-center gap-2">
              <User className="h-4 w-4" />
              Mensch ({counts.human})
            </span>
          </button>
          <button
            type="button"
            onClick={() => setFilter("new")}
            className={cn(
              "w-full rounded-full border px-3 py-1 text-left",
              filter === "new"
                ? "border-[color:var(--accent-600)] bg-[color:var(--accent-50)] text-[color:var(--accent-700)]"
                : "border-slate-200 text-slate-600 hover:border-slate-300",
            )}
          >
            <span className="inline-flex items-center gap-2">
              <Bot className="h-4 w-4" />
              Neu ({counts.fresh})
            </span>
          </button>
        </div>
        <div className="space-y-2">
          {filtered.map((item) => {
            const active = item.id === activeId;
            const unreadCount = Math.max(0, item.unread_count || 0);
            const showUnread = unreadCount > 0 && !active;
            const unreadLabel = unreadCount > 9 ? "9+" : `${unreadCount}`;
            const ChannelIcon = getChannelIcon(item.channel);
            const channelTint = getChannelTint(item.channel);
            const timestamp = formatTimestamp(item.last_message_at || item.last_message?.created_at);
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setActiveId(item.id)}
                className={cn(
                  "w-full rounded-xl border px-3 py-2 text-left transition",
                  active
                    ? "border-[color:var(--accent-600)] bg-[color:var(--accent-50)] text-slate-900"
                    : "border-slate-200 bg-white text-slate-700 hover:border-slate-300",
                )}
              >
                <div className="flex items-center justify-between gap-2 text-sm font-semibold">
                  <div className="flex min-w-0 items-center gap-2">
                    <span className="truncate">{item.display_name || item.external_id}</span>
                    {showUnread ? (
                      <span className="flex h-5 min-w-[20px] items-center justify-center rounded-full bg-amber-100 px-1 text-[10px] font-semibold text-amber-800">
                        {unreadLabel}
                      </span>
                    ) : null}
                  </div>
                  <span
                    className="text-[11px] font-medium text-slate-400"
                    title={item.last_message_at || item.last_message?.created_at || ""}
                  >
                    {timestamp}
                  </span>
                  <span
                    className={cn(
                      "rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase",
                      item.mode === "HUMAN" ? "bg-amber-100 text-amber-800" : "bg-slate-100 text-slate-700",
                    )}
                  >
                    {item.mode}
                  </span>
                </div>
                <div className="mt-0.5 flex items-center gap-2 text-[11px] text-slate-500">
                  <ChannelIcon className={cn("h-3 w-3", channelTint)} />
                  <span className="truncate">{item.display_name ? item.external_id : item.channel}</span>
                </div>
                <div className="mt-1 text-xs opacity-80 line-clamp-2">
                  {item.last_message?.content || "Keine Nachrichten"}
                </div>
              </button>
            );
          })}
        </div>
      </aside>

        <section className="flex flex-1 flex-col rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
          <div>
            <div className="text-sm font-semibold text-slate-800">
              {activeConversation?.display_name || activeConversation?.external_id || "Konversation"}
            </div>
            <div className="text-xs text-slate-500">{activeConversation?.channel || "WHATSAPP"}</div>
          </div>
          <button
            type="button"
            onClick={toggleMode}
            className={cn(
              "flex items-center gap-2 rounded-full px-3 py-1 text-xs font-semibold",
              activeConversation?.mode === "HUMAN"
                ? "bg-amber-500 text-white"
                : "bg-[color:var(--accent-600)] text-white",
            )}
          >
            {activeConversation?.mode === "HUMAN" ? <User className="h-3 w-3" /> : <Bot className="h-3 w-3" />}
            {activeConversation?.mode === "HUMAN" ? "Mensch aktiv" : "KI aktiv"}
          </button>
        </div>

        <div ref={scrollRef} className="flex-1 space-y-3 overflow-y-auto bg-slate-50 px-4 py-3">
          {messages.map((msg, idx) => {
            const isUser = msg.sender_type === "USER";
            const entities = msg.entities || [];
            return (
              <div key={msg.id} className={cn("flex", isUser ? "justify-start" : "justify-end")}>
                <div
                  className={cn(
                    "max-w-[70%] rounded-2xl px-3 py-2 text-sm shadow-sm",
                    isUser ? "bg-white text-slate-900" : "bg-[color:var(--accent-600)] text-white",
                  )}
                >
                  <div>{msg.content}</div>
                  {entities.length ? (
                    <div className={cn("mt-2 flex flex-wrap gap-2", isUser ? "text-slate-600" : "text-white/80")}>
                      {entities.map((entity, entityIdx) => {
                        const masked = entity.masked_value || entity.value || entity.type;
                        const label = entity.type.toUpperCase();
                        return (
                          <button
                            key={`${entity.type}-${entityIdx}`}
                            type="button"
                            className={cn(
                              "rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase",
                              isUser
                                ? "border-slate-200 bg-slate-100 text-slate-600"
                                : "border-white/20 bg-white/10 text-white/80",
                            )}
                            title={entity.value || masked}
                            onClick={async () => {
                              if (entity.value) {
                                await navigator.clipboard.writeText(entity.value);
                              }
                            }}
                          >
                            {label}: {masked}
                          </button>
                        );
                      })}
                    </div>
                  ) : null}
                  {!isUser && msg.delivery_status ? (
                    <div className="mt-1 text-[10px] opacity-70">
                      Status: {msg.delivery_status.toLowerCase()}
                    </div>
                  ) : null}
                  {!isUser ? (
                    <button
                      type="button"
                      className="mt-2 text-[11px] font-semibold text-white/80 underline underline-offset-4"
                      onClick={() => {
                        const question = getPreviousUserMessage(idx);
                        setFaqDraft({
                          question: question || "Frage ergänzen...",
                          answer: msg.content || "",
                        });
                        setFaqError("");
                      }}
                    >
                      Zu Wissensbasis hinzufügen
                    </button>
                  ) : null}
                  <div className="mt-1 text-[10px] opacity-70">
                    {new Date(msg.created_at).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" })}
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        <div className="border-t border-slate-200 px-4 py-3">
          {faqDraft ? (
            <div className="mb-3 rounded-xl border border-slate-200 bg-white p-3 text-sm">
              <div className="mb-2 text-xs font-semibold uppercase tracking-[0.2em] text-slate-400">
                Wissensbasis-Eintrag
              </div>
              <Input
                placeholder="Frage"
                value={faqDraft.question}
                onChange={(e) => setFaqDraft({ ...faqDraft, question: e.target.value })}
              />
              <div className="mt-2">
                <Textarea
                  placeholder="Antwort"
                  value={faqDraft.answer}
                  onChange={(e) => setFaqDraft({ ...faqDraft, answer: e.target.value })}
                />
              </div>
              {faqError ? <div className="mt-2 text-xs text-rose-600">{faqError}</div> : null}
              <div className="mt-2 flex gap-2">
                <button
                  type="button"
                  onClick={saveFaq}
                  disabled={faqSaving}
                  className="rounded-full bg-slate-900 px-4 py-1.5 text-xs font-semibold text-white disabled:opacity-50"
                >
                  Speichern
                </button>
                <button
                  type="button"
                  onClick={() => setFaqDraft(null)}
                  className="rounded-full border border-slate-200 px-4 py-1.5 text-xs font-semibold text-slate-600"
                >
                  Abbrechen
                </button>
              </div>
            </div>
          ) : null}
          <div className="flex gap-2">
            <input
              value={input}
              onChange={(event) => setInput(event.target.value)}
              placeholder="Antwort schreiben..."
              className="flex-1 rounded-full border border-slate-200 px-4 py-2 text-sm outline-none focus:border-slate-400"
              onKeyDown={(event) => {
                if (event.key === "Enter") sendMessage();
              }}
            />
            <button
              type="button"
              onClick={sendMessage}
              disabled={isSending || !input.trim()}
              className="rounded-full bg-slate-900 px-5 text-sm font-semibold text-white disabled:opacity-50"
            >
              Senden
            </button>
          </div>
        </div>
        </section>
      </div>
    </div>
  );
};
