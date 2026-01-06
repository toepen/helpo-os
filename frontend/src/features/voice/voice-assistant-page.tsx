import { useEffect, useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { useMutation, useQuery } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { api } from "@/lib/api";
import { useTenantSettings } from "@/hooks/use-tenant-settings";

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

export const VoiceAssistantPage = () => {
  const { data: tenantSettings, isLoading: settingsLoading, refetch } = useTenantSettings();
  const entitlement = tenantSettings?.entitlements?.voice_assistant;
  const isAddonActive = useMemo(() => {
    if (!entitlement) return false;
    if (entitlement.status === "active") return true;
    if (entitlement.status === "trial" && entitlement.trial_ends_at) {
      return new Date(entitlement.trial_ends_at).getTime() > Date.now();
    }
    return false;
  }, [entitlement]);
  const {
    handleSubmit,
    reset,
    watch,
    setValue,
  } = useForm<VoiceSettings>();
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  useQuery({
    queryKey: ["voice-settings"],
    queryFn: async () => (await api.get("/api/voice/settings")).data as VoiceSettings,
    enabled: isAddonActive,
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

  const activateMutation = useMutation({
    mutationFn: async () => (await api.post("/api/voice/addon/activate")).data,
    onSuccess: () => {
      refetch();
      setStatusMessage("Testphase aktiviert (7 Tage).");
    },
    onError: () => setStatusMessage("Aktivierung fehlgeschlagen."),
  });


  useEffect(() => {
    if (!statusMessage) return;
    const timer = window.setTimeout(() => setStatusMessage(null), 3000);
    return () => window.clearTimeout(timer);
  }, [statusMessage]);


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

  const content = !isAddonActive ? (
    <Card>
      <CardHeader>
        <CardTitle>Telefon‑Assistent Add‑on</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
          <p className="text-sm font-semibold text-slate-900">Mehr Umsatz durch Telefon‑Automatisierung</p>
          <p className="text-xs text-slate-500 mt-1">
            Ideal bei hohem Telefon‑Aufkommen. Einrichtung dauert ca. 10–15 Minuten.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Button variant="primary" onClick={() => activateMutation.mutate()} disabled={activateMutation.isLoading}>
            {activateMutation.isLoading ? "Aktiviere..." : "Testphase starten"}
          </Button>
          <span className="text-xs text-slate-500">7 Tage kostenlos testen</span>
        </div>
      </CardContent>
    </Card>
  ) : (
    <Card>
      <CardHeader>
        <CardTitle>Telefon‑Assistent</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-3">
          <p className="text-sm font-semibold text-slate-900">Schnell‑Setup</p>
          <p className="text-xs text-slate-500">
            Aktiviere den Assistenten und teste anschließend im Simulator.
          </p>
        </div>
        <div className="flex items-center justify-between rounded-lg border border-slate-200 bg-white px-4 py-3">
          <div>
            <p className="text-sm font-semibold text-slate-900">Assistent aktiv</p>
            <p className="text-xs text-slate-500">Antwortet auf Sprachnachrichten.</p>
          </div>
          <Checkbox
            checked={watch("voice_config.enabled") || false}
            onCheckedChange={(val) => setValue("voice_config.enabled", Boolean(val))}
          />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="primary" onClick={handleSubmit(onSubmit)} disabled={mutation.isLoading}>
            Speichern
          </Button>
          <Button variant="secondary" onClick={() => window.location.assign("/dashboard/bot")}>
            Im Simulator testen
          </Button>
          <Button variant="outline" onClick={() => window.location.assign("/dashboard/settings")}>
            Erweiterte Einstellungen
          </Button>
          {statusMessage ? <p className="text-sm text-slate-600">{statusMessage}</p> : null}
        </div>
      </CardContent>
    </Card>
  );

  return (
    <div className="space-y-6">
      {content}
    </div>
  );
};
