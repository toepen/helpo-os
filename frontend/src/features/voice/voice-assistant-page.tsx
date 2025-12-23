import { useEffect, useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { useMutation, useQuery } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { useVertical } from "@/hooks/use-vertical";

type VoiceSettings = {
  reply_mode?: "TEXT" | "VOICE" | "BOTH";
  locale?: string;
  voice_config?: {
    enabled?: boolean;
    blueprint?: string;
    channel?: string;
    provider?: string;
    language?: string;
    policy?: string;
    tool_allowlist?: string[];
    handover_keywords?: string[];
    max_tts_chars?: number;
    link_handling?: string;
    agent_id?: string;
    phone_number?: string;
    voice_id?: string;
    note?: string;
  };
};

const BLUEPRINT_OPTIONS: Record<string, { value: string; label: string }[]> = {
  gastro: [{ value: "GASTRO", label: "Gastronomie (Bestellung & Reservierung)" }],
  handwerk: [
    { value: "HANDWERK", label: "Handwerk (Anfrage & Rückruf)" },
    { value: "SERVICE", label: "Service (Anfrage & Termin)" },
  ],
  fahrschule: [{ value: "FAHRSCHULE", label: "Fahrschule (Info & Termin)" }],
};

const CHANNEL_OPTIONS = [
  { value: "WHATSAPP_AUDIO", label: "WhatsApp Sprachnachrichten" },
  { value: "PHONE_CALL", label: "Telefonanruf (Beta)" },
];

const PROVIDER_OPTIONS = [
  { value: "ELEVENLABS_NATIVE", label: "ElevenLabs (Telefon)" },
  { value: "WHATSAPP_ASYNC", label: "WhatsApp (Async)" },
];

const POLICY_OPTIONS = [
  { value: "only_if_voice_in", label: "Nur wenn Kunde eine Sprachnachricht sendet" },
  { value: "always", label: "Immer als Sprachnachricht antworten" },
  { value: "never", label: "Nie als Sprachnachricht antworten" },
];

const LINK_OPTIONS = [
  { value: "text_only", label: "Nur Text senden" },
  { value: "intro_then_link", label: "Kurzer Satz + Link" },
];

const TOOL_SETS: Record<string, { id: string; label: string }[]> = {
  gastro: [
    { id: "menu_link", label: "Speisekarte senden" },
    { id: "reservation_request", label: "Reservierung anfragen" },
    { id: "order_status", label: "Bestellstatus" },
    { id: "handover", label: "Mensch übernehmen lassen" },
  ],
  handwerk: [
    { id: "intake", label: "Auftrag aufnehmen" },
    { id: "photo_request", label: "Fotos anfordern" },
    { id: "callback_request", label: "Rückruf vereinbaren" },
    { id: "handover", label: "Mensch übernehmen lassen" },
  ],
  fahrschule: [
    { id: "course_info", label: "Infos & Preise" },
    { id: "booking_request", label: "Termin anfragen" },
    { id: "handover", label: "Mensch übernehmen lassen" },
  ],
};

export const VoiceAssistantPage = () => {
  const { verticalId } = useVertical();
  const {
    register,
    handleSubmit,
    reset,
    watch,
    setValue,
  } = useForm<VoiceSettings>();
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  const { data } = useQuery({
    queryKey: ["voice-settings"],
    queryFn: async () => (await api.get("/api/voice/settings")).data as VoiceSettings,
    onSuccess: (settings) => {
      reset({
        reply_mode: settings.reply_mode || "TEXT",
        locale: settings.locale || "de",
        voice_config: {
          blueprint: settings.voice_config?.blueprint || "GASTRO",
          channel: settings.voice_config?.channel || "WHATSAPP_AUDIO",
          provider: settings.voice_config?.provider || "WHATSAPP_ASYNC",
          language: settings.voice_config?.language || settings.locale || "de",
          policy: settings.voice_config?.policy || "only_if_voice_in",
          tool_allowlist: settings.voice_config?.tool_allowlist || [],
          handover_keywords: settings.voice_config?.handover_keywords || [],
          max_tts_chars: settings.voice_config?.max_tts_chars ?? 500,
          link_handling: settings.voice_config?.link_handling || "intro_then_link",
          agent_id: settings.voice_config?.agent_id,
          phone_number: settings.voice_config?.phone_number,
          voice_id: settings.voice_config?.voice_id,
          enabled: settings.voice_config?.enabled ?? false,
        },
      });
    },
  });

  const mutation = useMutation({
    mutationFn: async (values: VoiceSettings) => {
      await api.patch("/api/voice/settings", values);
    },
    onSuccess: () => setStatusMessage("Telefon-Assistent gespeichert."),
    onError: () => setStatusMessage("Speichern fehlgeschlagen."),
  });

  const provisionMutation = useMutation({
    mutationFn: async () => {
      const provider = watch("voice_config.provider");
      const res = await api.post("/api/voice/provision", { provider });
      return res.data;
    },
    onSuccess: (data) => {
      if (data?.agent_id) {
        setValue("voice_config.agent_id", data.agent_id);
      }
      setStatusMessage("Telefon-Assistent verbunden.");
    },
    onError: () => setStatusMessage("Provisionierung fehlgeschlagen."),
  });

  useEffect(() => {
    if (!statusMessage) return;
    const timer = window.setTimeout(() => setStatusMessage(null), 3000);
    return () => window.clearTimeout(timer);
  }, [statusMessage]);

  const selectedTools = watch("voice_config.tool_allowlist") || [];
  const handoverKeywords = watch("voice_config.handover_keywords") || [];
  const provider = watch("voice_config.provider") || "WHATSAPP_ASYNC";
  const toolOptions = useMemo(() => TOOL_SETS[verticalId] || TOOL_SETS.gastro, [verticalId]);
  const blueprintOptions = useMemo(
    () => BLUEPRINT_OPTIONS[verticalId] || BLUEPRINT_OPTIONS.gastro,
    [verticalId],
  );

  const toggleTool = (toolId: string) => {
    const next = new Set(selectedTools);
    if (next.has(toolId)) {
      next.delete(toolId);
    } else {
      next.add(toolId);
    }
    setValue("voice_config.tool_allowlist", Array.from(next));
  };

  const onSubmit = (values: VoiceSettings) => {
    const rawKeywords = (values.voice_config?.handover_keywords || []).join(", ");
    const list = rawKeywords
      .split(",")
      .map((k) => k.trim())
      .filter(Boolean);
    mutation.mutate({
      ...values,
      voice_config: {
        ...(values.voice_config || {}),
        handover_keywords: list,
      },
    });
  };

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Telefon-Assistent</CardTitle>
        </CardHeader>
        <CardContent className="space-y-6">
          <div className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-4 py-3">
            <div>
              <p className="text-sm font-semibold text-slate-900">Aktivieren</p>
              <p className="text-xs text-slate-500">
                Steuert, ob der Assistent Sprachnachrichten beantwortet.
              </p>
            </div>
            <Checkbox
              checked={watch("voice_config.enabled") || false}
              onCheckedChange={(val) => setValue("voice_config.enabled", Boolean(val))}
            />
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <div className="space-y-2">
              <label className="text-xs font-semibold text-slate-500 uppercase">Provider</label>
              <select
                className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm"
                {...register("voice_config.provider")}
              >
                {PROVIDER_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-2">
              <label className="text-xs font-semibold text-slate-500 uppercase">Blueprint</label>
              <select
                className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm"
                {...register("voice_config.blueprint")}
              >
                {blueprintOptions.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-2">
              <label className="text-xs font-semibold text-slate-500 uppercase">Kanal</label>
              <select
                className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm"
                {...register("voice_config.channel")}
              >
                {CHANNEL_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
              <p className="text-[11px] text-slate-400">Telefonanruf ist in Vorbereitung.</p>
            </div>

            <div className="space-y-2">
              <label className="text-xs font-semibold text-slate-500 uppercase">Sprache</label>
              <select
                className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm"
                {...register("voice_config.language")}
              >
                <option value="de">Deutsch</option>
                <option value="id">Indonesisch</option>
                <option value="en">Englisch</option>
              </select>
            </div>

            <div className="space-y-2">
              <label className="text-xs font-semibold text-slate-500 uppercase">Antwortmodus</label>
              <select
                className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm"
                {...register("reply_mode")}
              >
                <option value="TEXT">Nur Text</option>
                <option value="VOICE">Nur Sprachnachricht</option>
                <option value="BOTH">Text + Sprachnachricht</option>
              </select>
            </div>

            <div className="space-y-2">
              <label className="text-xs font-semibold text-slate-500 uppercase">Antwort-Policy</label>
              <select
                className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm"
                {...register("voice_config.policy")}
              >
                {POLICY_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>

            {provider === "ELEVENLABS_NATIVE" ? (
              <div className="space-y-2">
                <label className="text-xs font-semibold text-slate-500 uppercase">ElevenLabs Voice ID</label>
                <Input {...register("voice_config.voice_id")} placeholder="z.B. 21m00Tcm4TlvDq8ikWAM" />
              </div>
            ) : null}
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            {provider === "ELEVENLABS_NATIVE" ? (
              <div className="space-y-2">
                <label className="text-xs font-semibold text-slate-500 uppercase">Agent ID</label>
                <Input {...register("voice_config.agent_id")} placeholder="Wird automatisch gesetzt" />
              </div>
            ) : null}

            {provider === "ELEVENLABS_NATIVE" ? (
              <div className="space-y-2">
                <label className="text-xs font-semibold text-slate-500 uppercase">Telefonnummer</label>
                <Input {...register("voice_config.phone_number")} placeholder="+49 ..." />
              </div>
            ) : null}

            <div className="space-y-2">
              <label className="text-xs font-semibold text-slate-500 uppercase">Link-Verhalten</label>
              <select
                className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm"
                {...register("voice_config.link_handling")}
              >
                {LINK_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-2">
              <label className="text-xs font-semibold text-slate-500 uppercase">Max. Sprachlänge</label>
              <Input
                type="number"
                min={100}
                max={2000}
                {...register("voice_config.max_tts_chars", { valueAsNumber: true })}
              />
            </div>
          </div>

          <div>
            <label className="text-xs font-semibold text-slate-500 uppercase">Tool-Freigaben</label>
            <div className="mt-2 grid gap-2 md:grid-cols-2">
              {toolOptions.map((tool) => (
                <label
                  key={tool.id}
                  className="flex items-center gap-2 rounded-md border border-slate-200 bg-white px-3 py-2 text-sm"
                >
                  <Checkbox
                    checked={selectedTools.includes(tool.id)}
                    onCheckedChange={() => toggleTool(tool.id)}
                  />
                  {tool.label}
                </label>
              ))}
            </div>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <div className="space-y-2">
              <label className="text-xs font-semibold text-slate-500 uppercase">Handover-Keywords</label>
              <Textarea
                rows={3}
                value={handoverKeywords.join(", ")}
                onChange={(e) =>
                  setValue(
                    "voice_config.handover_keywords",
                    e.target.value.split(",").map((k) => k.trim()).filter(Boolean),
                  )
                }
                placeholder="hilfe, mitarbeiter, chef"
              />
            </div>

            <div className="space-y-2">
              <label className="text-xs font-semibold text-slate-500 uppercase">Hinweis für Team</label>
              <Textarea
                rows={3}
                {...register("voice_config.note")}
                placeholder="Kurz erklären, wann der Telefon-Assistent genutzt wird."
              />
            </div>
          </div>
        </CardContent>
      </Card>

      <div className="flex items-center gap-3">
        <Button variant="primary" onClick={handleSubmit(onSubmit)} disabled={mutation.isLoading}>
          Speichern
        </Button>
        {provider === "ELEVENLABS_NATIVE" ? (
          <Button
            variant="secondary"
            onClick={() => provisionMutation.mutate()}
            disabled={provisionMutation.isLoading}
          >
            Agent erstellen
          </Button>
        ) : null}
        {statusMessage ? <p className="text-sm text-slate-600">{statusMessage}</p> : null}
      </div>
    </div>
  );
};
