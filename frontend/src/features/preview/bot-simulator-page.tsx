import { useEffect, useMemo, useRef, useState } from "react";
import { Bot, BrainCircuit, RefreshCw, SendHorizontal, Smartphone } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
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
  | { id: string; role: "assistant"; kind: "text"; text: string }
  | { id: string; role: "assistant"; kind: "image"; text?: string; imageUrl?: string }
  | { id: string; role: "assistant"; kind: "buttons"; text: string; buttons: { id: string; title: string }[] }
  | {
      id: string;
      role: "assistant";
      kind: "list";
      text: string;
      header?: string;
      rows: { id: string; title: string; description?: string }[];
    };

type DebugState = {
  intent?: string;
  next_step?: string;
  order_cart?: any[];
  order_total?: number;
  order_type?: string;
  payment_status?: string;
  waiting_for_location?: boolean;
  entities?: Record<string, any>;
  pending_cart?: any[];
  checkout_confirmed?: boolean;
  pending_change?: any;
};

type StateDiff = {
  key: string;
  before: string;
  after: string;
};

const renderTextWithLinks = (text: string) => {
  const urlRegex = /(https?:\/\/[^\s]+)/gi;
  const parts = text.split(urlRegex);
  return parts.map((part, idx) => {
    if (/^https?:\/\//i.test(part)) {
      const label = part.includes("/s/") ? "🍽️ Speisekarte öffnen" : part;
      return (
        <a
          key={`link-${idx}`}
          href={part}
          target="_blank"
          rel="noreferrer"
          className="text-emerald-700 font-semibold hover:underline"
        >
          {label}
        </a>
      );
    }
    return <span key={`text-${idx}`}>{part}</span>;
  });
};

const buildMessagesFromOutputs = (outputs: BotOutput[]): ChatMessage[] => {
  return outputs.flatMap((payload, idx) => {
    if (payload.text?.body) {
      return [
        {
          id: `bot-text-${idx}-${Date.now()}`,
          role: "assistant",
          kind: "text",
          text: payload.text.body,
        },
      ];
    }

    if (payload.type === "image") {
      return [
        {
          id: `bot-image-${idx}-${Date.now()}`,
          role: "assistant",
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
          id: `bot-buttons-${idx}-${Date.now()}`,
          role: "assistant",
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
          id: `bot-list-${idx}-${Date.now()}`,
          role: "assistant",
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
          id: `bot-template-${idx}-${Date.now()}`,
          role: "assistant",
          kind: "text",
          text: `Template-Nachricht: ${payload.template?.name || "Unbekannt"}`,
        },
      ];
    }

    return [];
  });
};

export const BotSimulatorPage = () => {
  const [sessionId, setSessionId] = useState(() => crypto.randomUUID());
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "welcome",
      role: "assistant",
      kind: "text",
      text: "Hallo! Ich bin dein KI-Assistent. Was möchtest du bestellen?",
    },
  ]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [personaOverride, setPersonaOverride] = useState("Du bist ein höflicher, effizienter Kellner.");
  const [debugState, setDebugState] = useState<DebugState | null>(null);
  const [debugMessages, setDebugMessages] = useState<any[]>([]);
  const [historyMessages, setHistoryMessages] = useState<any[]>([]);
  const [showHistory, setShowHistory] = useState(false);
  const [stateDiffs, setStateDiffs] = useState<StateDiff[]>([]);
  const [showDiffs, setShowDiffs] = useState(() => {
    if (typeof window === "undefined") return false;
    return window.localStorage.getItem("botlab_show_diffs") === "true";
  });
  const lastHistoryTsRef = useRef<number>(0);
  const [shopUrl, setShopUrl] = useState<string | null>(null);
  const [showShop, setShowShop] = useState(false);

  const canSend = input.trim().length > 0 && !isLoading;

  const lastStep = useMemo(() => {
    if (!debugState) return "IDLE";
    return debugState.intent || debugState.next_step || "IDLE";
  }, [debugState]);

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

  const computeDiffs = (prev: DebugState | null, next: DebugState | null): StateDiff[] => {
    if (!next) return [];
    const keys: (keyof DebugState)[] = [
      "intent",
      "next_step",
      "order_cart",
      "order_total",
      "order_type",
      "payment_status",
      "waiting_for_location",
    ];
    const diffs: StateDiff[] = [];
    keys.forEach((key) => {
      const before = prev ? prev[key] : undefined;
      const after = next[key];
      const beforeStr = before === undefined ? "" : JSON.stringify(before);
      const afterStr = after === undefined ? "" : JSON.stringify(after);
      if (beforeStr !== afterStr) {
        diffs.push({
          key: String(key),
          before: beforeStr || "—",
          after: afterStr || "—",
        });
      }
    });
    return diffs;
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
        persona_override: personaOverride.trim() || null,
        interactive: interactive || null,
      });

      const outputs = (response.data?.outputs || []) as BotOutput[];
      const debug = response.data?.debug || {};
      const nextMessages = buildMessagesFromOutputs(outputs);
      const nextState = debug?.state || null;

      setMessages((prev) => [...prev, ...nextMessages]);
      setDebugState((prev) => {
        setStateDiffs(computeDiffs(prev, nextState));
        return nextState;
      });
      setDebugMessages(debug?.messages || []);

      const linkRegex = /(https?:\/\/[^\s]+\/s\/[^\s]+)/i;
      for (const msg of nextMessages) {
        if (msg.role === "assistant" && msg.kind === "text") {
          const match = msg.text.match(linkRegex);
          if (match) {
            setShopUrl(match[1]);
            setShowShop(true);
            break;
          }
        }
      }
    } catch (err: any) {
      setError("Antwort konnte nicht geladen werden.");
    } finally {
      setIsLoading(false);
    }
  };

  const loadHistory = async (injectNew: boolean) => {
    try {
      const response = await api.post("/api/bot/history", { session_id: sessionId });
      const entries = response.data?.messages || [];
      setHistoryMessages(entries);
      if (entries.length) {
        const latestTs = Math.max(
          ...entries.map((m: any) => (m.ts ? new Date(m.ts).getTime() : 0)),
        );
        if (!lastHistoryTsRef.current) {
          lastHistoryTsRef.current = latestTs;
          return;
        }
        if (injectNew) {
          const fresh = entries.filter(
            (m: any) =>
              m.role === "ai" &&
              m.ts &&
              new Date(m.ts).getTime() > lastHistoryTsRef.current,
          );
          if (fresh.length) {
            setMessages((prev) => [
              ...prev,
              ...fresh.map((m: any, idx: number) => ({
                id: `history-ai-${Date.now()}-${idx}`,
                role: "assistant" as const,
                kind: "text" as const,
                text: m.content,
              })),
            ]);
          }
        }
        lastHistoryTsRef.current = Math.max(lastHistoryTsRef.current, latestTs);
      }
    } catch (err: any) {
      setError("Verlauf konnte nicht geladen werden.");
    }
  };

  const clearHistory = async () => {
    try {
      await api.post("/api/bot/clear", { session_id: sessionId });
      setHistoryMessages([]);
    } catch (err: any) {
      setError("Verlauf konnte nicht gelöscht werden.");
    }
  };

  const handleSubmit = async () => {
    const value = input;
    setInput("");
    await sendMessage(value);
  };

  const resetSession = async () => {
    const newSession = crypto.randomUUID();
    try {
      await api.post("/api/bot/clear", { session_id: sessionId });
    } catch (err: any) {
      // ignore
    }
    setSessionId(newSession);
    setMessages([
      {
        id: "welcome",
        role: "assistant",
        kind: "text",
        text: "Neuer Testlauf gestartet. Was möchtest du bestellen?",
      },
    ]);
    setDebugState(null);
    setDebugMessages([]);
    setError(null);
    setHistoryMessages([]);
    setShowHistory(false);
    setStateDiffs([]);
    setShowDiffs(false);
    setShopUrl(null);
    setShowShop(false);
  };

  useEffect(() => {
    if (!showHistory) return;
    loadHistory(false);
    const interval = setInterval(() => loadHistory(false), 2500);
    return () => clearInterval(interval);
  }, [showHistory, sessionId]);

  useEffect(() => {
    loadHistory(true);
    const interval = setInterval(() => loadHistory(true), 2500);
    return () => clearInterval(interval);
  }, [sessionId]);

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Bot Simulator</h1>
          <p className="text-sm text-slate-500">Teste Antworten, Flows und Persona im sicheren Sandbox-Modus.</p>
        </div>
        <Button variant="outline" className="gap-2" onClick={resetSession}>
          <RefreshCw className="w-4 h-4" />
          Session zurücksetzen
        </Button>
      </div>

      <div className="grid lg:grid-cols-[1.4fr_1fr] gap-6">
        <div className="bg-slate-100 rounded-2xl border border-slate-200 p-6 flex justify-center items-center">
          <div className="relative w-[360px] h-[690px] bg-white rounded-[2.8rem] border-[10px] border-slate-900 shadow-2xl overflow-hidden flex flex-col">
            <div className="absolute top-0 left-1/2 -translate-x-1/2 w-36 h-6 bg-slate-900 rounded-b-xl z-20" />
            <div className="bg-[#075E54] text-white pt-9 pb-3 px-4 flex items-center gap-3">
              <div className="w-9 h-9 bg-white/20 rounded-full flex items-center justify-center">
                <Bot className="w-4 h-4" />
              </div>
              <div>
                <p className="text-sm font-semibold">Dein Shop Bot</p>
                <p className="text-[11px] text-white/70">Simulator</p>
              </div>
            </div>

            <div className="flex-1 bg-[#E5DDD5] p-4 overflow-y-auto space-y-3">
              {messages.map((message) => {
                if (message.role === "user") {
                  return (
                    <div key={message.id} className="flex justify-end">
                      <div className="max-w-[80%] rounded-lg bg-[#DCF8C6] text-slate-900 px-3 py-2 text-sm shadow">
                        {message.text}
                      </div>
                    </div>
                  );
                }

                if (message.kind === "image") {
                  return (
                    <div key={message.id} className="flex justify-start">
                      <div className="max-w-[82%] rounded-lg bg-white px-3 py-2 text-sm shadow space-y-2">
                        {message.imageUrl ? (
                          <img src={message.imageUrl} alt="Bild" className="rounded-md w-full object-cover" />
                        ) : null}
                        {message.text ? <p>{message.text}</p> : null}
                      </div>
                    </div>
                  );
                }

                if (message.kind === "buttons") {
                  return (
                    <div key={message.id} className="flex justify-start">
                      <div className="max-w-[82%] rounded-lg bg-white px-3 py-2 text-sm shadow space-y-2">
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
                      <div className="max-w-[82%] rounded-lg bg-white px-3 py-2 text-sm shadow space-y-2">
                        <p>{message.text}</p>
                        <div className="rounded-md border border-slate-200 bg-slate-50 p-2">
                          <p className="text-xs font-semibold text-slate-700 mb-2">
                            {message.header || "Auswahl"}
                          </p>
                          <div className="grid gap-2">
                            {message.rows.map((row) => (
                              <button
                                key={row.id}
                                className={cn(
                                  "w-full text-left rounded-md border border-slate-200 bg-white px-3 py-2",
                                  "hover:border-emerald-400 hover:text-emerald-700 transition-colors",
                                )}
                                onClick={() => sendMessage(row.title, { type: "list", id: row.id, title: row.title })}
                              >
                                <p className="text-sm font-semibold">{row.title}</p>
                                {row.description ? <p className="text-xs text-slate-500">{row.description}</p> : null}
                              </button>
                            ))}
                          </div>
                        </div>
                      </div>
                    </div>
                  );
                }

                return (
                  <div key={message.id} className="flex justify-start">
                    <div className="max-w-[82%] rounded-lg bg-white px-3 py-2 text-sm shadow">
                      {renderTextWithLinks(message.text)}
                    </div>
                  </div>
                );
              })}
              {isLoading ? (
                <div className="text-xs text-slate-500 text-center animate-pulse">Schreibt…</div>
              ) : null}
            </div>

            <div className="p-3 bg-white border-t flex gap-2">
              <Input
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Nachricht schreiben"
                className="rounded-full"
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    if (canSend) handleSubmit();
                  }
                }}
              />
              <Button size="icon" className="rounded-full bg-[#075E54]" onClick={handleSubmit} disabled={!canSend}>
                <SendHorizontal className="w-4 h-4 text-white" />
              </Button>
            </div>
          </div>
        </div>

        <div className="flex flex-col gap-4">
          <Card className="p-5">
            <div className="flex items-center justify-between mb-3">
              <div>
                <p className="text-sm font-semibold text-slate-900">Mini‑Katalog</p>
                <p className="text-xs text-slate-500">Öffnet automatisch bei Link im Chat.</p>
              </div>
              <div className="flex gap-2">
                {shopUrl ? (
                  <Button variant="secondary" size="sm" onClick={() => setShowShop((prev) => !prev)}>
                    {showShop ? "Schließen" : "Öffnen"}
                  </Button>
                ) : null}
                {shopUrl ? (
                  <Button variant="outline" size="sm" onClick={() => window.open(shopUrl, "_blank")}>
                    Im Tab öffnen
                  </Button>
                ) : null}
              </div>
            </div>
            {shopUrl && showShop ? (
              <div className="rounded-2xl overflow-hidden border border-slate-200 bg-slate-50">
                <iframe
                  title="Mini-Katalog"
                  src={shopUrl}
                  className="w-full h-[420px]"
                />
              </div>
            ) : (
              <p className="text-xs text-slate-500">
                Noch kein Shop-Link erkannt. Sende z. B. “Menü bitte”.
              </p>
            )}
          </Card>

          <Card className="p-5">
            <div className="flex items-center gap-2 text-slate-900 font-semibold mb-4">
              <BrainCircuit className="w-5 h-5 text-emerald-600" />
              Debug Console
            </div>

            <div className="space-y-5">
              <div>
                <label className="text-xs font-semibold text-slate-500 uppercase">System Prompt (Live)</label>
                <Textarea
                  value={personaOverride}
                  onChange={(e) => setPersonaOverride(e.target.value)}
                  className="mt-2 h-28 text-xs font-mono bg-slate-50"
                />
                <p className="text-[11px] text-slate-400 mt-1">
                  Änderungen gelten nur für diesen Testlauf und werden nicht gespeichert.
                </p>
              </div>

              <div>
                <label className="text-xs font-semibold text-slate-500 uppercase">Aktueller Intent</label>
                <div className="mt-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-700">
                  {lastStep}
                </div>
              </div>

              <div>
                <label className="text-xs font-semibold text-slate-500 uppercase">Extrahierte Daten</label>
                <div className="mt-2 space-y-2 text-xs text-slate-700">
                  <div className="flex items-center justify-between">
                    <span>Warenkorb</span>
                    <span>{debugState?.order_cart?.length || 0} Positionen</span>
                  </div>
                  <pre className="rounded-lg bg-slate-900 text-emerald-300 p-3 overflow-x-auto text-[11px]">
                    {JSON.stringify(debugState?.order_cart || [], null, 2)}
                  </pre>
                  <div className="flex items-center justify-between">
                    <span>Vorgemerkte Artikel</span>
                    <span>{debugState?.pending_cart?.length || 0}</span>
                  </div>
                  <pre className="rounded-lg bg-slate-900 text-amber-300 p-3 overflow-x-auto text-[11px]">
                    {JSON.stringify(debugState?.pending_cart || [], null, 2)}
                  </pre>
                  <div className="flex items-center justify-between">
                    <span>Offene Änderung</span>
                    <span>{debugState?.pending_change ? "Ja" : "—"}</span>
                  </div>
                  <pre className="rounded-lg bg-slate-900 text-rose-300 p-3 overflow-x-auto text-[11px]">
                    {JSON.stringify(debugState?.pending_change || {}, null, 2)}
                  </pre>
                  <div className="flex items-center justify-between">
                    <span>Entities</span>
                    <span>{debugState?.entities ? "Erkannt" : "—"}</span>
                  </div>
                  <pre className="rounded-lg bg-slate-900 text-sky-300 p-3 overflow-x-auto text-[11px]">
                    {JSON.stringify(debugState?.entities || {}, null, 2)}
                  </pre>
                </div>
              </div>

              <div className="grid gap-2 text-xs text-slate-600">
                <div className="flex items-center justify-between">
                  <span>Schritt</span>
                  <span>{debugState?.next_step || "-"}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span>Zahlstatus</span>
                  <span>{debugState?.payment_status || "-"}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span>Bestelltyp</span>
                  <span>{debugState?.order_type || "-"}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span>Standort erwartet</span>
                  <span>{debugState?.waiting_for_location ? "Ja" : "Nein"}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span>Checkout bestätigt</span>
                  <span>{debugState?.checkout_confirmed ? "Ja" : "Nein"}</span>
                </div>
              </div>

              <div>
                <div className="flex items-center justify-between">
                  <label className="text-xs font-semibold text-slate-500 uppercase">State-Änderungen</label>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() =>
                      setShowDiffs((prev) => {
                        const next = !prev;
                        if (typeof window !== "undefined") {
                          window.localStorage.setItem("botlab_show_diffs", String(next));
                        }
                        return next;
                      })
                    }
                  >
                    {showDiffs ? "Ausblenden" : "Anzeigen"}
                  </Button>
                </div>
                {showDiffs ? (
                  <div className="mt-2 space-y-2">
                    {stateDiffs.length === 0 ? (
                      <p className="text-xs text-slate-400">Keine neuen Änderungen.</p>
                    ) : (
                      stateDiffs.map((diff, idx) => (
                        <div key={`${diff.key}-${idx}`} className="rounded-lg border border-slate-200 bg-white p-2">
                          <p className="text-[10px] uppercase text-slate-400">{diff.key}</p>
                          <p className="text-xs text-slate-600">Vorher: {diff.before}</p>
                          <p className="text-xs text-slate-800">Nachher: {diff.after}</p>
                        </div>
                      ))
                    )}
                  </div>
                ) : (
                  <p className="mt-2 text-xs text-slate-400">Debug-Details sind ausgeblendet.</p>
                )}
              </div>
            </div>
          </Card>

          <Card className="p-5">
            <div className="flex items-center gap-2 text-slate-900 font-semibold mb-3">
              <Smartphone className="w-5 h-5 text-slate-600" />
              Letzte Agent-Ausgaben
            </div>
            {debugMessages.length === 0 ? (
              <p className="text-xs text-slate-500">Noch keine Debug-Nachrichten.</p>
            ) : (
              <div className="space-y-2 max-h-64 overflow-y-auto">
                {debugMessages.slice(-6).map((msg, idx) => (
                  <div key={`${msg.role}-${idx}`} className="rounded-lg border border-slate-200 bg-slate-50 p-2">
                    <p className="text-[10px] uppercase text-slate-400">{msg.role}</p>
                    <p className="text-xs text-slate-700 whitespace-pre-wrap">{msg.content}</p>
                  </div>
                ))}
              </div>
            )}
          </Card>

          <Card className="p-5">
            <div className="flex items-center justify-between mb-3">
              <div>
                <p className="text-sm font-semibold text-slate-900">Verlauf</p>
                <p className="text-xs text-slate-500">Auto-Refresh alle 2,5 Sek.</p>
              </div>
              <div className="flex gap-2">
                <Button variant="secondary" size="sm" onClick={() => setShowHistory((prev) => !prev)}>
                  {showHistory ? "Ausblenden" : "Anzeigen"}
                </Button>
                <Button variant="outline" size="sm" onClick={clearHistory}>
                  Löschen
                </Button>
              </div>
            </div>
            {showHistory ? (
              <div className="space-y-2 max-h-64 overflow-y-auto">
                {historyMessages.length === 0 ? (
                  <p className="text-xs text-slate-500">Kein Verlauf gespeichert.</p>
                ) : (
                  historyMessages.map((msg, idx) => (
                    <div key={`${msg.role}-${idx}`} className="rounded-lg border border-slate-200 bg-slate-50 p-2">
                      <div className="flex items-center justify-between text-[10px] uppercase text-slate-400">
                        <span>{msg.role}</span>
                        <span>{formatRelativeTime(msg.ts)}</span>
                      </div>
                      <p className="text-xs text-slate-700 whitespace-pre-wrap">{msg.content}</p>
                    </div>
                  ))
                )}
              </div>
            ) : (
              <p className="text-xs text-slate-500">Verlauf ist ausgeblendet.</p>
            )}
          </Card>
        </div>
      </div>


      {error ? <p className="text-sm text-red-600">{error}</p> : null}
    </div>
  );
};
