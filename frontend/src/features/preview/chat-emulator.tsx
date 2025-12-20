import { useEffect, useMemo, useState } from "react";
import { Bot, Loader2, RefreshCw, SendHorizontal } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";

type BotOutput = {
  type?: string;
  text?: { body?: string };
  image?: { link?: string; caption?: string };
  interactive?: {
    type?: "button" | "list";
    body?: { text?: string };
    action?: {
      buttons?: { reply?: { id?: string; title?: string } }[];
      button?: string;
      sections?: { title?: string; rows?: { id?: string; title?: string; description?: string }[] }[];
    };
    header?: { text?: string };
  };
  template?: { name?: string };
};

type ChatMessage =
  | { id: string; role: "user"; text: string }
  | { id: string; role: "bot"; kind: "text"; text: string }
  | { id: string; role: "bot"; kind: "image"; text?: string; imageUrl?: string }
  | { id: string; role: "bot"; kind: "buttons"; text: string; buttons: { id: string; title: string }[] }
  | {
      id: string;
      role: "bot";
      kind: "list";
      text: string;
      header?: string;
      rows: { id: string; title: string; description?: string }[];
    };

type DebugPayload = {
  messages?: { role: string; content: string; tool_calls?: any }[];
  state?: Record<string, any>;
};

const buildMessagesFromOutputs = (outputs: BotOutput[]): ChatMessage[] => {
  return outputs.flatMap((payload, idx) => {
    if (payload.text?.body) {
      return [
        {
          id: `bot-text-${idx}`,
          role: "bot",
          kind: "text",
          text: payload.text.body,
        },
      ];
    }

    if (payload.type === "image") {
      return [
        {
          id: `bot-image-${idx}`,
          role: "bot",
          kind: "image",
          text: payload.image?.caption,
          imageUrl: payload.image?.link,
        },
      ];
    }

    if (payload.type === "interactive" && payload.interactive?.type === "button") {
      const buttons =
        payload.interactive?.action?.buttons?.map((btn, bIdx) => ({
          id: btn.reply?.id || `btn-${idx}-${bIdx}`,
          title: btn.reply?.title || "Option",
        })) || [];
      return [
        {
          id: `bot-buttons-${idx}`,
          role: "bot",
          kind: "buttons",
          text: payload.interactive?.body?.text || "Bitte auswählen:",
          buttons,
        },
      ];
    }

    if (payload.type === "interactive" && payload.interactive?.type === "list") {
      const rows =
        payload.interactive?.action?.sections?.[0]?.rows?.map((row, rIdx) => ({
          id: row.id || `row-${idx}-${rIdx}`,
          title: row.title || "Option",
          description: row.description || "",
        })) || [];
      return [
        {
          id: `bot-list-${idx}`,
          role: "bot",
          kind: "list",
          text: payload.interactive?.body?.text || "Bitte auswählen:",
          header: payload.interactive?.header?.text,
          rows,
        },
      ];
    }

    if (payload.type === "template") {
      return [
        {
          id: `bot-template-${idx}`,
          role: "bot",
          kind: "text",
          text: `Template-Nachricht: ${payload.template?.name || "Unbekannt"}`,
        },
      ];
    }

    return [];
  });
};

export const ChatEmulator = () => {
  const [sessionId, setSessionId] = useState(() => crypto.randomUUID());
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [usePersonaOverride, setUsePersonaOverride] = useState(false);
  const [personaOverride, setPersonaOverride] = useState("");
  const [debug, setDebug] = useState<DebugPayload | null>(null);
  const [activeList, setActiveList] = useState<ChatMessage | null>(null);
  const [historyMessages, setHistoryMessages] = useState<DebugPayload["messages"]>([]);
  const [showHistory, setShowHistory] = useState(false);

  const canSend = input.trim().length > 0 && !isLoading;

  const debugLines = useMemo(() => {
    if (!debug) return "";
    return JSON.stringify(debug, null, 2);
  }, [debug]);

  const formatRelativeTime = (iso?: string) => {
    if (!iso) return "";
    const ts = new Date(iso);
    if (Number.isNaN(ts.getTime())) return "";
    const diffMs = Date.now() - ts.getTime();
    const diffSec = Math.max(0, Math.floor(diffMs / 1000));
    if (diffSec < 10) return "gerade eben";
    if (diffSec < 60) return `vor ${diffSec} Sek.`;
    const diffMin = Math.floor(diffSec / 60);
    if (diffMin < 60) return `vor ${diffMin} Min.`;
    const diffH = Math.floor(diffMin / 60);
    if (diffH < 24) return `vor ${diffH} Std.`;
    const diffD = Math.floor(diffH / 24);
    if (diffD === 1) return "vor 1 Tag";
    return `vor ${diffD} Tagen`;
  };

  const sendMessage = async (
    text: string,
    interactive?: { type: "button" | "list"; id: string; title: string },
  ) => {
    const trimmed = text.trim();
    if (!trimmed) return;
    setError(null);
    setIsLoading(true);

    setMessages((prev) => [
      ...prev,
      {
        id: `user-${Date.now()}`,
        role: "user",
        text: trimmed,
      },
    ]);

    try {
      const response = await api.post("/api/bot/chat", {
        session_id: sessionId,
        user_message: trimmed,
        persona_override: usePersonaOverride && personaOverride.trim() ? personaOverride.trim() : null,
        interactive: interactive || null,
      });

      const outputs = (response.data?.outputs || []) as BotOutput[];
      const debugPayload = response.data?.debug as DebugPayload | undefined;
      const botMessages = buildMessagesFromOutputs(outputs);

      setMessages((prev) => [...prev, ...botMessages]);
      setDebug(debugPayload || null);
    } catch (err: any) {
      setError("Nachricht konnte nicht gesendet werden.");
    } finally {
      setIsLoading(false);
    }
  };

  const handleSubmit = async () => {
    const value = input;
    setInput("");
    await sendMessage(value);
  };

  const resetSession = () => {
    setSessionId(crypto.randomUUID());
    setMessages([]);
    setDebug(null);
    setInput("");
    setError(null);
    setActiveList(null);
    setHistoryMessages([]);
    setShowHistory(false);
  };

  const loadHistory = async () => {
    try {
      const response = await api.post("/api/bot/history", { session_id: sessionId });
      setHistoryMessages(response.data?.messages || []);
      setShowHistory(true);
    } catch (err: any) {
      setError("Verlauf konnte nicht geladen werden.");
    }
  };

  const clearHistory = async () => {
    try {
      await api.post("/api/bot/clear", { session_id: sessionId });
      setHistoryMessages([]);
      setShowHistory(false);
    } catch (err: any) {
      setError("Verlauf konnte nicht gelöscht werden.");
    }
  };

  useEffect(() => {
    if (!showHistory) return;
    loadHistory();
    const interval = setInterval(loadHistory, 2500);
    return () => clearInterval(interval);
  }, [showHistory, sessionId]);

  return (
    <div className="relative h-full flex flex-col md:flex-row bg-slate-950 text-slate-100">
      <div className="flex-1 border-b md:border-b-0 md:border-r border-slate-800 flex flex-col">
        <div className="p-5 border-b border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-full bg-emerald-500/20 flex items-center justify-center">
              <Bot className="w-5 h-5 text-emerald-300" />
            </div>
            <div>
              <p className="text-base font-semibold">Systemtest</p>
              <p className="text-xs text-slate-400">WhatsApp-Vorschau ohne Versand</p>
            </div>
          </div>
          <Button variant="outline" size="sm" className="gap-2" onClick={resetSession}>
            <RefreshCw className="w-4 h-4" />
            Neuer Testlauf
          </Button>
        </div>

        <div className="p-5 border-b border-slate-800 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-semibold">Persona überschreiben</p>
              <p className="text-xs text-slate-400">
                Änderungen gelten nur für diesen Testlauf und werden nicht gespeichert.
              </p>
            </div>
            <Switch checked={usePersonaOverride} onCheckedChange={setUsePersonaOverride} />
          </div>
          <Textarea
            value={personaOverride}
            onChange={(e) => setPersonaOverride(e.target.value)}
            placeholder="z. B. Du bist ein humorvoller Gastgeber, antworte kurz und locker."
            className="min-h-[120px] bg-slate-900 border-slate-800 text-slate-100"
            disabled={!usePersonaOverride}
          />
        </div>

        <div className="flex-1 overflow-y-auto p-5">
          <div className="mx-auto w-full max-w-[380px] space-y-4">
            {messages.length === 0 ? (
              <div className="text-center text-sm text-slate-400">
                Starte einen Test-Chat, um Antworten zu sehen.
              </div>
            ) : null}
            {messages.map((message) => {
              if (message.role === "user") {
                return (
                  <div key={message.id} className="flex justify-end">
                    <div className="bg-emerald-500 text-white rounded-2xl px-4 py-2 text-sm max-w-[80%]">
                      {message.text}
                    </div>
                  </div>
                );
              }

              if (message.kind === "image") {
                return (
                  <div key={message.id} className="flex justify-start">
                    <div className="bg-slate-800 rounded-2xl px-4 py-3 text-sm max-w-[80%] space-y-2">
                      {message.imageUrl ? (
                        <img src={message.imageUrl} alt="Bild" className="rounded-xl w-full object-cover" />
                      ) : null}
                      {message.text ? <p className="text-slate-100">{message.text}</p> : null}
                    </div>
                  </div>
                );
              }

              if (message.kind === "buttons") {
                return (
                  <div key={message.id} className="flex justify-start">
                    <div className="bg-slate-800 rounded-2xl px-4 py-3 text-sm max-w-[80%] space-y-3">
                      <p>{message.text}</p>
                      <div className="grid gap-2">
                        {message.buttons.map((btn) => (
                          <Button
                            key={btn.id}
                            variant="secondary"
                            className="justify-start"
                            onClick={() => sendMessage(btn.title, { type: "button", id: btn.id, title: btn.title })}
                          >
                            {btn.title}
                          </Button>
                        ))}
                      </div>
                    </div>
                  </div>
                );
              }

              if (message.kind === "list") {
                return (
                  <div key={message.id} className="flex justify-start">
                    <div className="bg-slate-800 rounded-2xl px-4 py-3 text-sm max-w-[80%] space-y-3">
                      <p>{message.text}</p>
                      <Button
                        variant="secondary"
                        onClick={() => setActiveList(message)}
                        className="w-full justify-between"
                      >
                        {message.header || "Menü"} <span>Öffnen</span>
                      </Button>
                    </div>
                  </div>
                );
              }

              return (
                <div key={message.id} className="flex justify-start">
                  <div className="bg-slate-800 rounded-2xl px-4 py-2 text-sm max-w-[80%]">{message.text}</div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="p-5 border-t border-slate-800">
          {error ? <p className="text-xs text-red-400 mb-2">{error}</p> : null}
          <div className="flex gap-2">
            <Input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Nachricht schreiben"
              className="bg-slate-900 border-slate-800 text-slate-100"
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  if (canSend) handleSubmit();
                }
              }}
            />
            <Button onClick={handleSubmit} disabled={!canSend} className="gap-2">
              {isLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <SendHorizontal className="w-4 h-4" />}
              Senden
            </Button>
          </div>
        </div>
      </div>

      <div className="w-full md:w-[360px] bg-slate-900 border-t md:border-t-0 md:border-l border-slate-800 flex flex-col">
        <div className="p-4 border-b border-slate-800">
          <p className="text-sm font-semibold">Debug-Ansicht</p>
          <p className="text-xs text-slate-400">LangGraph-Status und Tool-Aufrufe</p>
          <div className="mt-3 flex gap-2">
            <Button variant="secondary" size="sm" onClick={loadHistory}>
              Verlauf laden
            </Button>
            <Button variant="outline" size="sm" onClick={clearHistory}>
              Verlauf löschen
            </Button>
          </div>
        </div>
        <div className="flex-1 overflow-y-auto p-4">
          {showHistory ? (
            <div className="space-y-2">
              {historyMessages.length === 0 ? (
                <p className="text-xs text-slate-400">Kein Verlauf gespeichert.</p>
              ) : (
                historyMessages.map((msg, idx) => (
                  <div key={`${msg.role}-${idx}`} className="rounded-lg border border-slate-800 bg-slate-950 p-2">
                    <div className="flex items-center justify-between text-[10px] uppercase tracking-wide text-slate-500">
                      <span>{msg.role}</span>
                      <span>{formatRelativeTime(msg.ts)}</span>
                    </div>
                    <p className="text-xs text-slate-200 whitespace-pre-wrap">{msg.content}</p>
                  </div>
                ))
              )}
            </div>
          ) : (
            <pre className="text-xs text-slate-300 whitespace-pre-wrap break-words">
              {debugLines || "Noch keine Debug-Daten."}
            </pre>
          )}
        </div>
      </div>

      {activeList && activeList.kind === "list" ? (
        <div className="absolute inset-0 bg-black/60 flex items-end justify-center">
          <div className="bg-slate-900 w-full max-w-[380px] rounded-t-2xl p-4">
            <div className="flex items-center justify-between mb-3">
              <p className="text-sm font-semibold">{activeList.header || "Auswahl"}</p>
              <Button variant="ghost" size="sm" onClick={() => setActiveList(null)}>
                Schließen
              </Button>
            </div>
            <div className="grid gap-2 max-h-[60vh] overflow-y-auto">
              {activeList.rows.map((row) => (
                <button
                  key={row.id}
                  className={cn(
                    "w-full text-left rounded-xl border border-slate-800 bg-slate-950 px-3 py-2",
                    "hover:border-emerald-400 hover:text-emerald-200 transition-colors",
                  )}
                  onClick={() => {
                    setActiveList(null);
                    sendMessage(row.title, { type: "list", id: row.id, title: row.title });
                  }}
                >
                  <p className="text-sm font-semibold">{row.title}</p>
                  {row.description ? <p className="text-xs text-slate-400">{row.description}</p> : null}
                </button>
              ))}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
};
