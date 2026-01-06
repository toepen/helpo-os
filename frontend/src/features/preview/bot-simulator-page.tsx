import { useEffect, useMemo, useRef, useState } from "react";
import { Bot, BrainCircuit, Mic, RefreshCw, SendHorizontal, Smartphone, Square } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { PageToolbar } from "@/components/layout/page-toolbar";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useTenantSettings } from "@/hooks/use-tenant-settings";
import { useAuth } from "@/hooks/use-auth";
import { useMutation } from "@tanstack/react-query";

type BotOutput = {
  type?: string;
  text?: { body?: string };
  image?: { link?: string; caption?: string };
  audio?: { data?: string };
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
  audio?: { id?: string };
};

type ChatMessage =
  | { id: string; role: "user"; text: string }
  | { id: string; role: "user"; kind: "audio"; label: string }
  | { id: string; role: "assistant"; kind: "text"; text: string }
  | { id: string; role: "assistant"; kind: "image"; text?: string; imageUrl?: string }
  | { id: string; role: "assistant"; kind: "audio"; label: string; src?: string }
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
  const normalized = text.replace(/🍽️\s*Speisekarte öffnen:\s*/i, "");
  const urlRegex = /(https?:\/\/[^\s]+)/gi;
  const parts = normalized.split(urlRegex);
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

    if (payload.type === "audio") {
      return [
        {
          id: `bot-audio-${idx}-${Date.now()}`,
          role: "assistant",
          kind: "audio",
          label: "Sprachnachricht",
          src: payload.audio?.data,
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
  const { user } = useAuth();
  const [sessionId, setSessionId] = useState(() => {
    if (typeof window === "undefined") return crypto.randomUUID();
    const stored = window.localStorage.getItem("botlab_session_id");
    if (stored) return stored;
    const fresh = crypto.randomUUID();
    window.localStorage.setItem("botlab_session_id", fresh);
    return fresh;
  });
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "welcome",
      role: "assistant",
      kind: "text",
      text: "Hallo! Ich bin dein KI-Assistent. Was möchtest du bestellen?",
    },
  ]);
  const messagesRef = useRef<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [personaOverride, setPersonaOverride] = useState("Du bist ein höflicher, effizienter Kellner.");
  const [demoTab, setDemoTab] = useState<"text" | "voice" | "shop">("text");
  const [showAdvanced, setShowAdvanced] = useState(false);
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
  const seenHistoryRef = useRef<Set<string>>(new Set());
  const sessionStartRef = useRef<number>(Date.now());
  const hasHydratedRef = useRef(false);
  const [shopUrl, setShopUrl] = useState<string | null>(null);
  const [showShop, setShowShop] = useState(false);
  const defaultShopUrl = useMemo(() => {
    if (typeof window === "undefined" || !user?.tenantId) return null;
    return `${window.location.origin}/s/${user.tenantId}`;
  }, [user?.tenantId]);
  const resolvedShopUrl = shopUrl || defaultShopUrl;
  const isOwner = user?.role === "OWNER";
  const [isRecording, setIsRecording] = useState(false);
  const [recordSeconds, setRecordSeconds] = useState(0);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const recordChunksRef = useRef<Blob[]>([]);
  const recordTimerRef = useRef<number | null>(null);
  const { data: settings } = useTenantSettings();
  const activateAddon = useMutation({
    mutationFn: async () => (await api.post("/api/voice/addon/activate")).data,
  });
  const voiceAssistantEnabled = settings?.feature_flags?.voice_assistant !== false;
  const [voiceTestLog, setVoiceTestLog] = useState<{ id: string; tool: string; result: string }[]>([]);
  const tomorrowDate = useMemo(() => {
    const next = new Date();
    next.setDate(next.getDate() + 1);
    return next.toISOString().slice(0, 10);
  }, []);
  const [voiceTestDate, setVoiceTestDate] = useState(tomorrowDate);
  const [voiceTestTime, setVoiceTestTime] = useState("18:00");
  const [voiceTestParty, setVoiceTestParty] = useState(2);
  const [voiceTestPhone, setVoiceTestPhone] = useState("");

  const canSend = input.trim().length > 0 && !isLoading;

  const lastStep = useMemo(() => {
    if (!debugState) return "IDLE";
    return debugState.intent || debugState.next_step || "IDLE";
  }, [debugState]);

  const normalizeTs = (value?: string) => {
    if (!value) return "";
    if (/Z$|[+-]\d\d:\d\d$/.test(value)) return value;
    return `${value}Z`;
  };

  const formatRelativeTime = (iso?: string) => {
    if (!iso) return "";
    const ts = new Date(normalizeTs(iso));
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
    audioPayload?: { base64: string; mime: string },
  ) => {
    const trimmed = text.trim();
    if (!trimmed && !audioPayload) return;
    setError(null);
    setIsLoading(true);
    setMessages((prev) => {
      if (audioPayload) {
        return [
          ...prev,
          {
            id: `user-audio-${Date.now()}`,
            role: "user",
            kind: "audio",
            label: "Sprachnachricht",
          },
        ];
      }
      return [
        ...prev,
        {
          id: `user-${Date.now()}`,
          role: "user",
          text: trimmed,
        },
      ];
    });

    try {
      const response = await api.post("/api/bot/chat", {
        session_id: sessionId,
        user_message: trimmed,
        audio_base64: audioPayload?.base64,
        audio_mime: audioPayload?.mime,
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
      const detail = err?.response?.data?.detail;
      setError(detail || "Antwort konnte nicht geladen werden.");
    } finally {
      setIsLoading(false);
    }
  };

  const runVoiceTest = async (tool: string) => {
    setError(null);
    try {
      const payload: Record<string, any> = { tool };
      if (tool === "request_booking") {
        payload.date = voiceTestDate;
        payload.time = voiceTestTime;
        payload.party_size = voiceTestParty;
        if (voiceTestPhone.trim()) {
          payload.customer_phone = voiceTestPhone.trim();
        }
      }
      if (tool === "order_status" && voiceTestPhone.trim()) {
        payload.customer_phone = voiceTestPhone.trim();
      }
      const res = await api.post("/api/voice/test", payload);
      const result = res.data?.result || "OK";
      setVoiceTestLog((prev) => [
        { id: `${tool}-${Date.now()}`, tool, result },
        ...prev.slice(0, 5),
      ]);
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Voice-Test fehlgeschlagen.");
    }
  };

  const runDemoOrder = async (params: { orderType: "DELIVERY" | "PICKUP"; paymentMethod?: string }) => {
    setError(null);
    try {
      const res = await api.post("/api/bot/demo-order", {
        session_id: sessionId,
        order_type: params.orderType,
        payment_method: params.paymentMethod,
      });
      const list = (res.data?.messages || []) as Array<{ content?: string; text?: string }>;
      const demoMessages = list.map((entry, idx) => ({
        id: `demo-${Date.now()}-${idx}`,
        role: "assistant" as const,
        kind: "text" as const,
        text: entry.content || entry.text || "",
      }));
      setMessages((prev) => [...prev, ...demoMessages]);
    } catch (err: any) {
      const detail = err?.response?.data?.detail;
      setError(detail || "Demo konnte nicht gestartet werden.");
    }
  };

  useEffect(() => {
    messagesRef.current = messages;
  }, [messages]);

  const loadHistory = async (injectNew: boolean) => {
    try {
      const response = await api.post("/api/bot/history", { session_id: sessionId });
      const entries = response.data?.messages || [];
      setHistoryMessages(entries);
      if (!injectNew && entries.length && !hasHydratedRef.current) {
        const hydrated = entries.flatMap((entry: any, idx: number) => {
          if (entry.role === "human") {
            return [
              {
                id: `history-user-${idx}`,
                role: "user" as const,
                text: entry.content,
              },
            ];
          }
          if (typeof entry.content === "string" && entry.content.startsWith("__buttons__:")) {
            const raw = entry.content.replace("__buttons__:", "");
            const buttons = raw.split("||").map((part: string, bIdx: number) => {
              const [title, id] = part.split("::");
              return {
                id: id || `btn-${idx}-${bIdx}`,
                title: title || "Option",
              };
            });
            return [
              {
                id: `history-btn-${idx}`,
                role: "assistant" as const,
                kind: "buttons" as const,
                text: "Bitte auswählen:",
                buttons,
              },
            ];
          }
          return [
            {
              id: `history-ai-${idx}`,
              role: "assistant" as const,
              kind: "text" as const,
              text: entry.content,
            },
          ];
        });
        setMessages(hydrated);
        hasHydratedRef.current = true;
      }
      if (entries.length) {
        const latestTs = Math.max(
          ...entries.map((m: any) => (m.ts ? new Date(normalizeTs(m.ts)).getTime() : 0)),
        );
        const baseline = lastHistoryTsRef.current || sessionStartRef.current;
        if (injectNew) {
          const fresh = entries.filter(
            (m: any) =>
              m.role === "ai" &&
              m.ts &&
              new Date(normalizeTs(m.ts)).getTime() > baseline,
          );
          if (fresh.length) {
            const existingTexts = new Set(
              messagesRef.current
                .filter((m) => m.role === "assistant" && "text" in m)
                .map((m: any) => m.text),
            );
            const unique = fresh.filter((m: any) => {
              const key = `${m.ts || ""}:${m.content || ""}`;
              if (seenHistoryRef.current.has(key)) return false;
              if (existingTexts.has(m.content)) return false;
              seenHistoryRef.current.add(key);
              return true;
            });
            if (unique.length) {
              setMessages((prev) => [
                ...prev,
                ...unique.flatMap((m: any, idx: number) => {
                  if (typeof m.content === "string" && m.content.startsWith("__buttons__:")) {
                    const raw = m.content.replace("__buttons__:", "");
                    const buttons = raw.split("||").map((part: string, bIdx: number) => {
                      const [title, id] = part.split("::");
                      return {
                        id: id || `btn-${idx}-${bIdx}`,
                        title: title || "Option",
                      };
                    });
                    return [
                      {
                        id: `history-btn-${Date.now()}-${idx}`,
                        role: "assistant" as const,
                        kind: "buttons" as const,
                        text: "Bitte auswählen:",
                        buttons,
                      },
                    ];
                  }
                  return [
                    {
                      id: `history-ai-${Date.now()}-${idx}`,
                      role: "assistant" as const,
                      kind: "text" as const,
                      text: m.content,
                    },
                  ];
                }),
              ]);
            }
          }
        }
        lastHistoryTsRef.current = Math.max(baseline, latestTs);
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

  const toBase64 = (blob: Blob): Promise<string> =>
    new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onloadend = () => {
        const result = reader.result;
        if (typeof result === "string") {
          const [, base64] = result.split(",", 2);
          resolve(base64 || "");
        } else {
          reject(new Error("Invalid audio payload"));
        }
      };
      reader.onerror = () => reject(new Error("Audio read failed"));
      reader.readAsDataURL(blob);
    });

  const startRecording = async () => {
    if (!navigator.mediaDevices?.getUserMedia) {
      setError("Audio-Aufnahme wird in diesem Browser nicht unterstützt.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      recordChunksRef.current = [];
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          recordChunksRef.current.push(event.data);
        }
      };
      recorder.onstop = async () => {
        const blob = new Blob(recordChunksRef.current, { type: recorder.mimeType || "audio/webm" });
        recordChunksRef.current = [];
        stream.getTracks().forEach((track) => track.stop());
        if (recordTimerRef.current) {
          window.clearInterval(recordTimerRef.current);
          recordTimerRef.current = null;
        }
        setRecordSeconds(0);
        try {
          const base64 = await toBase64(blob);
          await sendMessage("", undefined, { base64, mime: blob.type || "audio/webm" });
        } catch (err) {
          setError("Sprachnachricht konnte nicht gesendet werden.");
        }
      };
      mediaRecorderRef.current = recorder;
      recorder.start();
      setIsRecording(true);
      setRecordSeconds(0);
      if (recordTimerRef.current) {
        window.clearInterval(recordTimerRef.current);
      }
      recordTimerRef.current = window.setInterval(() => {
        setRecordSeconds((prev) => prev + 1);
      }, 1000);
    } catch (err) {
      setError("Mikrofonzugriff wurde blockiert.");
    }
  };

  const stopRecording = () => {
    mediaRecorderRef.current?.stop();
    setIsRecording(false);
  };

  const cancelRecording = () => {
    if (recordTimerRef.current) {
      window.clearInterval(recordTimerRef.current);
      recordTimerRef.current = null;
    }
    setRecordSeconds(0);
    recordChunksRef.current = [];
    mediaRecorderRef.current?.stop();
    mediaRecorderRef.current = null;
    setIsRecording(false);
  };

  const resetSession = async () => {
    const newSession = crypto.randomUUID();
    try {
      await api.post("/api/bot/clear", { session_id: sessionId });
    } catch (err: any) {
      // ignore
    }
    setSessionId(newSession);
    if (typeof window !== "undefined") {
      window.localStorage.setItem("botlab_session_id", newSession);
    }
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
    setVoiceTestLog([]);
    lastHistoryTsRef.current = 0;
    seenHistoryRef.current = new Set();
    sessionStartRef.current = Date.now();
    hasHydratedRef.current = false;
  };

  useEffect(() => {
    if (!showHistory) return;
    loadHistory(false);
    const interval = setInterval(() => loadHistory(false), 2500);
    return () => clearInterval(interval);
  }, [showHistory, sessionId]);

  useEffect(() => {
    loadHistory(false);
    const interval = setInterval(() => loadHistory(true), 2500);
    return () => clearInterval(interval);
  }, [sessionId]);

  useEffect(() => {
    if (typeof window !== "undefined") {
      window.localStorage.setItem("botlab_session_id", sessionId);
    }
  }, [sessionId]);

  useEffect(() => {
    hasHydratedRef.current = false;
  }, [sessionId]);

  return (
    <div className="flex flex-col gap-6">
      <PageToolbar
        title="Bot Simulator"
        subtitle="Teste Antworten, Flows und Persona im sicheren Sandbox-Modus."
        filters={[
          <Button
            key="text-demo"
            size="sm"
            variant={demoTab === "text" ? "primary" : "secondary"}
            className="gap-2"
            onClick={() => setDemoTab("text")}
          >
            <Smartphone className="w-4 h-4" />
            Text Demo
          </Button>,
          <Button
            key="voice-demo"
            size="sm"
            variant={demoTab === "voice" ? "primary" : "secondary"}
            className="gap-2"
            onClick={() => setDemoTab("voice")}
          >
            <Mic className="w-4 h-4" />
            Voice Demo
          </Button>,
          <Button
            key="shop-demo"
            size="sm"
            variant={demoTab === "shop" ? "primary" : "secondary"}
            className="gap-2"
            onClick={() => setDemoTab("shop")}
          >
            <Smartphone className="w-4 h-4" />
            Shop Demo
          </Button>,
        ]}
        actions={
          <Button variant="outline" className="gap-2" onClick={resetSession}>
            <RefreshCw className="w-4 h-4" />
            Session zurücksetzen
          </Button>
        }
      />

      <div className="grid lg:grid-cols-[1.4fr_1fr] gap-6">
        <div className="bg-slate-100 rounded-2xl border border-slate-200 p-1 pt-4 flex justify-center items-start">
          {demoTab === "text" ? (
            <div className="relative w-[320px] h-[600px] bg-white rounded-[2.2rem] border-[7px] border-slate-900 shadow-2xl overflow-hidden flex flex-col">
              <div className="absolute top-0 left-1/2 -translate-x-1/2 w-28 h-4 bg-slate-900 rounded-b-xl z-20" />
              <div className="bg-[#075E54] text-white pt-3 pb-3 px-4 flex items-center gap-3">
                <div className="w-9 h-9 bg-white/20 rounded-full flex items-center justify-center">
                  <Bot className="w-4 h-4" />
                </div>
                <div>
                  <p className="text-sm font-medium">Dein Shop Bot</p>
                  <p className="text-[11px] text-white/70">Simulator</p>
                </div>
              </div>

              <div className="flex-1 bg-[#E5DDD5] p-4 overflow-y-auto space-y-3">
                {messages.map((message) => {
                  if (message.role === "user" && "text" in message) {
                    return (
                      <div key={message.id} className="flex justify-end">
                        <div className="max-w-[80%] rounded-lg bg-[#DCF8C6] text-slate-900 px-3 py-2 text-sm shadow">
                          {message.text}
                        </div>
                      </div>
                    );
                  }
                  if (message.role === "user" && message.kind === "audio") {
                    return (
                      <div key={message.id} className="flex justify-end">
                        <div className="max-w-[80%] rounded-lg bg-[#DCF8C6] text-slate-900 px-3 py-2 text-sm shadow">
                          <div className="flex items-center gap-2 text-slate-700">
                            <span className="inline-flex h-2.5 w-2.5 rounded-full bg-emerald-600" />
                            <span className="text-xs font-medium">{message.label}</span>
                          </div>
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
                            <p className="text-xs font-medium text-slate-700 mb-2">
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
                                  <p className="text-sm font-medium">{row.title}</p>
                                  {row.description ? <p className="text-xs text-slate-500">{row.description}</p> : null}
                                </button>
                              ))}
                            </div>
                          </div>
                        </div>
                      </div>
                    );
                  }

                  if (message.kind === "audio") {
                    return (
                      <div key={message.id} className="flex justify-start">
                        <div className="max-w-[82%] rounded-lg bg-white px-3 py-2 text-sm shadow">
                          <div className="flex items-center gap-2 text-slate-700">
                            <span className="inline-flex h-2.5 w-2.5 rounded-full bg-emerald-500" />
                            <span className="text-xs font-medium">{message.label}</span>
                          </div>
                          {message.src ? (
                            <audio className="mt-2 w-full" controls src={message.src}>
                              Dein Browser unterstützt keine Audio-Ausgabe.
                            </audio>
                          ) : (
                            <p className="text-[11px] text-slate-500 mt-1">Audio wurde nicht geladen.</p>
                          )}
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
                <Button
                  type="button"
                  size="icon"
                  variant="outline"
                  className={cn("rounded-full", isRecording ? "border-emerald-500 text-emerald-600" : "")}
                  onClick={isRecording ? stopRecording : startRecording}
                  disabled={isLoading}
                >
                  {isRecording ? <Square className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
                </Button>
                {isRecording ? (
                  <div className="flex items-center gap-2 px-2">
                    <span className="inline-flex h-2 w-2 rounded-full bg-rose-500 animate-pulse" />
                    <span className="text-xs text-slate-600 font-medium">{recordSeconds}s</span>
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      className="text-xs text-slate-500 hover:text-slate-700"
                      onClick={cancelRecording}
                    >
                      Abbrechen
                    </Button>
                  </div>
                ) : null}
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
          ) : demoTab === "voice" ? (
            <Card className="w-full max-w-[520px] p-8">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-medium text-slate-900">Voice Output</p>
                  <p className="text-xs text-slate-500">Live‑Demo mit Sprachantworten.</p>
                </div>
                <div className="flex items-center gap-2 text-[11px] text-slate-500">
                  <span className="inline-flex h-2 w-2 rounded-full bg-emerald-500 animate-pulse" />
                  Aktiv
                </div>
              </div>
              <div className="mt-6 flex items-center justify-center">
                <div className="flex items-end gap-2">
                  {[10, 18, 14, 26, 16, 22, 12].map((height, idx) => (
                    <span
                      key={`bar-${idx}`}
                      className="w-2 rounded-full bg-[color:var(--accent-500)] animate-pulse"
                      style={{ height, animationDelay: `${idx * 120}ms` }}
                    />
                  ))}
                </div>
              </div>
              <div className="mt-6 rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
                Simuliert eine Gesprächsantwort. Starte einen Voice‑Test, um Antworten zu sehen.
              </div>
            </Card>
          ) : (
            <Card className="w-full max-w-[760px] p-6">
              <div className="flex items-center justify-between mb-3">
                <div>
                  <p className="text-sm font-medium text-slate-900">Shop Demo</p>
                  <p className="text-xs text-slate-500">
                    Katalog ansehen, Testbestellung senden und Zahlungsfluss prüfen.
                  </p>
                </div>
                <div className="flex gap-2">
                  <Button variant="secondary" size="sm" onClick={() => setShowShop((prev) => !prev)}>
                    {showShop ? "Schließen" : "Öffnen"}
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => resolvedShopUrl && window.open(resolvedShopUrl, "_blank")}
                    disabled={!resolvedShopUrl}
                  >
                    Im Tab öffnen
                  </Button>
                </div>
              </div>
              {resolvedShopUrl && showShop ? (
                <div className="rounded-2xl overflow-hidden border border-slate-200 bg-slate-50">
                  <iframe title="Mini-Katalog" src={resolvedShopUrl} className="w-full h-[620px]" />
                </div>
              ) : (
                <p className="text-xs text-slate-500">
                  Demo-Shop lädt automatisch. Optional: Sende „Menü bitte” in der Text Demo.
                </p>
              )}
            </Card>
          )}
        </div>

        <div className="flex flex-col gap-4">
          {demoTab === "voice" ? (
            <Card className="p-5">
              <div className="flex items-center justify-between mb-3">
                <div>
                  <p className="text-sm font-medium text-slate-900">Telefon‑Assistent Demo</p>
                  <p className="text-xs text-slate-500">
                    Teste Voice‑Flows (ElevenLabs) ohne echten Anruf.
                  </p>
                </div>
                <Button variant="primary" size="sm" onClick={() => activateAddon.mutate()}>
                  Add‑on aktivieren
                </Button>
              </div>
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
                Empfohlen für Unternehmen mit hohem Telefon‑Volumen. Standard‑Setup dauert ca. 10 Minuten.
              </div>
              <div className="mt-4 grid gap-3 md:grid-cols-2">
                <div className="space-y-2">
                  <label className="text-xs font-medium text-slate-500 uppercase">Datum</label>
                  <Input type="date" value={voiceTestDate} onChange={(e) => setVoiceTestDate(e.target.value)} />
                </div>
                <div className="space-y-2">
                  <label className="text-xs font-medium text-slate-500 uppercase">Uhrzeit</label>
                  <Input type="time" value={voiceTestTime} onChange={(e) => setVoiceTestTime(e.target.value)} />
                </div>
                <div className="space-y-2">
                  <label className="text-xs font-medium text-slate-500 uppercase">Personen</label>
                  <Input
                    type="number"
                    min={1}
                    value={voiceTestParty}
                    onChange={(e) => setVoiceTestParty(Number(e.target.value || 1))}
                  />
                </div>
                <div className="space-y-2">
                  <label className="text-xs font-medium text-slate-500 uppercase">Telefon (optional)</label>
                  <Input
                    placeholder="z.B. 49123456789"
                    value={voiceTestPhone}
                    onChange={(e) => setVoiceTestPhone(e.target.value)}
                  />
                </div>
              </div>
              <div className="mt-4 grid gap-2 md:grid-cols-2">
                <Button variant="secondary" onClick={() => runVoiceTest("menu_link")} disabled={!voiceAssistantEnabled}>
                  Menü‑Link testen
                </Button>
                <Button variant="secondary" onClick={() => runVoiceTest("request_booking")} disabled={!voiceAssistantEnabled}>
                  Termin anfragen
                </Button>
                <Button variant="secondary" onClick={() => runVoiceTest("order_status")} disabled={!voiceAssistantEnabled}>
                  Status prüfen
                </Button>
                <Button variant="secondary" onClick={() => runVoiceTest("handover")} disabled={!voiceAssistantEnabled}>
                  Handover testen
                </Button>
              </div>
              <div className="mt-4 space-y-2">
                {!voiceAssistantEnabled ? (
                  <p className="text-xs text-slate-500">
                    Add‑on deaktiviert. Aktiviere es, um Voice‑Tests auszuführen.
                  </p>
                ) : voiceTestLog.length === 0 ? (
                  <p className="text-xs text-slate-500">Noch keine Tests ausgeführt.</p>
                ) : (
                  voiceTestLog.map((entry) => (
                    <div key={entry.id} className="rounded-lg border border-slate-200 bg-slate-50 p-2">
                      <p className="text-[10px] uppercase text-slate-400">{entry.tool}</p>
                      <p className="text-xs text-slate-700">{entry.result}</p>
                    </div>
                  ))
                )}
              </div>
            </Card>
          ) : null}

          {demoTab === "text" ? (
          <>
          {isOwner ? (
            <Card className="p-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-medium text-slate-900">Erweiterte Ansicht</p>
                  <p className="text-xs text-slate-500">Debug-Details nur für Admins.</p>
                </div>
                <Button size="sm" variant="secondary" onClick={() => setShowAdvanced((prev) => !prev)}>
                  {showAdvanced ? "Ausblenden" : "Anzeigen"}
                </Button>
              </div>
            </Card>
          ) : null}

          {showAdvanced && isOwner ? (
          <>
          <Card className="p-5">
            <div className="flex items-center gap-2 text-slate-900 font-medium mb-4">
              <BrainCircuit className="w-5 h-5 text-emerald-600" />
              Debug Console
            </div>

            <div className="space-y-5">
              <div>
                <label className="text-xs font-medium text-slate-500 uppercase">System Prompt (Live)</label>
                <Textarea
                  value={personaOverride}
                  onChange={(e) => setPersonaOverride(e.target.value)}
                  className="mt-2 h-28 text-xs bg-slate-50"
                />
                <p className="text-[11px] text-slate-400 mt-1">
                  Änderungen gelten nur für diesen Testlauf und werden nicht gespeichert.
                </p>
              </div>

              <div>
                <label className="text-xs font-medium text-slate-500 uppercase">Aktueller Intent</label>
                <div className="mt-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-700">
                  {lastStep}
                </div>
              </div>

              <div>
                <label className="text-xs font-medium text-slate-500 uppercase">Extrahierte Daten</label>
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
                  <label className="text-xs font-medium text-slate-500 uppercase">State-Änderungen</label>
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
            <div className="flex items-center gap-2 text-slate-900 font-medium mb-3">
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
                <p className="text-sm font-medium text-slate-900">Verlauf</p>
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
          </>
          ) : null}
          </>
          ) : null}

          {demoTab === "shop" ? (
            <Card className="p-5">
              <div className="flex items-center justify-between mb-3">
                <div>
                  <p className="text-sm font-medium text-slate-900">Order Updates Demo</p>
                  <p className="text-xs text-slate-500">
                    Simuliere Bestellstatus und Zahlungsfluss im Chat.
                  </p>
                </div>
              </div>
              <div className="grid gap-2 md:grid-cols-2">
                <Button variant="secondary" onClick={() => runDemoOrder({ orderType: "PICKUP", paymentMethod: "CASH" })}>
                  Abholung (Bar)
                </Button>
                <Button variant="secondary" onClick={() => runDemoOrder({ orderType: "DELIVERY", paymentMethod: "PAYPAL" })}>
                  Lieferung (PayPal)
                </Button>
                <Button variant="secondary" onClick={() => runDemoOrder({ orderType: "DELIVERY", paymentMethod: "STRIPE" })}>
                  Lieferung (Karte)
                </Button>
                <Button variant="secondary" onClick={() => runDemoOrder({ orderType: "PICKUP" })}>
                  Abholung (Standard)
                </Button>
              </div>
            </Card>
          ) : null}
        </div>
      </div>


      {error ? <p className="text-sm text-red-600">{error}</p> : null}
    </div>
  );
};
