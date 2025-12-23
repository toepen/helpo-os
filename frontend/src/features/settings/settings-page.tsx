import { useEffect, useState } from "react";
import { Calendar, CreditCard, Layers, Palette, Settings as SettingsIcon, Truck, Users } from "lucide-react";
import { useForm } from "react-hook-form";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { PageToolbar } from "@/components/layout/page-toolbar";
import { api } from "@/lib/api";
import type { TenantSettings } from "@/hooks/use-tenant-settings";
import { useVertical } from "@/hooks/use-vertical";

type SettingsForm = TenantSettings & {
  minimum_order_eur?: string;
  delivery_fee_eur?: string;
};

const HEX_COLOR_PATTERN = /^#([0-9a-fA-F]{3}){1,2}$/;
const FEATURE_PRESETS: Record<string, Record<string, boolean>> = {
  lite: {
    orders: true,
    orders_move_status: false,
    drivers: true,
    appointments: true,
    inbox: true,
    menu_manage: true,
    menu_upload_csv: false,
    settings_access: true,
    notifications_templates: false,
    reports: false,
    reports_done: false,
    reports_feedback: false,
    reports_tax: false,
    broadcasts: false,
    broadcasts_create: false,
    broadcasts_preview: false,
    broadcasts_send: false,
    reviews: false,
    reviews_list: false,
    reviews_metrics: false,
    reviews_optouts: false,
    bot_simulator: false,
    voice_assistant: false,
    delivery: true,
  },
  pro: {
    orders: true,
    orders_move_status: true,
    drivers: true,
    appointments: true,
    inbox: true,
    menu_manage: true,
    menu_upload_csv: true,
    settings_access: true,
    notifications_templates: true,
    reports: true,
    reports_done: true,
    reports_feedback: true,
    reports_tax: true,
    broadcasts: true,
    broadcasts_create: true,
    broadcasts_preview: true,
    broadcasts_send: true,
    reviews: true,
    reviews_list: true,
    reviews_metrics: true,
    reviews_optouts: true,
    bot_simulator: true,
    voice_assistant: true,
    delivery: true,
  },
};

export const SettingsPage = () => {
  const queryClient = useQueryClient();
  const { vertical } = useVertical();
  const {
    register,
    handleSubmit,
    reset,
    watch,
    setValue,
    formState: { errors },
  } = useForm<SettingsForm>();
  const [statusMessage, setStatusMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [deliveryTestLoading, setDeliveryTestLoading] = useState(false);
  const [activeTab, setActiveTab] = useState<
    "general" | "payments" | "delivery" | "appointments" | "handover" | "branding" | "features"
  >("general");

  const { data } = useQuery({
    queryKey: ["settings"],
    queryFn: async () => (await api.get("/api/menu/settings")).data as SettingsForm,
    onSuccess: (d) => reset(d),
  });

  const mutation = useMutation({
    mutationFn: async (values: SettingsForm) => {
      const minimumOrder = Number.parseFloat(values.minimum_order_eur || "0");
      const deliveryFee = Number.parseFloat(values.delivery_fee_eur || "0");
      const formData = new FormData();
      formData.append("opening_hours", values.opening_hours || "");
      formData.append("payment_methods", values.payment_methods || "");
      formData.append("address_imprint", values.address_imprint || "");
      formData.append("ai_persona_instructions", values.ai_persona_instructions || "");
      formData.append("locale", values.locale || "de");
      formData.append("reply_mode", values.reply_mode || "TEXT");
      formData.append("voice_config", JSON.stringify(values.voice_config || {}));
      formData.append("vat_rate_percent", String(values.vat_rate_percent ?? 19));
      formData.append("whatsapp_business_number", values.whatsapp_business_number || "");
      formData.append("minimum_order_cents", String(Number.isFinite(minimumOrder) ? Math.round(minimumOrder * 100) : 0));
      formData.append("delivery_fee_cents", String(Number.isFinite(deliveryFee) ? Math.round(deliveryFee * 100) : 0));
      formData.append("cash_enabled", String(values.payment_config?.cash_enabled ?? false));
      formData.append("card_at_door_enabled", String(values.payment_config?.card_at_door_enabled ?? false));
      formData.append("paypal_enabled", String(values.payment_config?.paypal_enabled ?? false));
      formData.append("stripe_enabled", String(values.payment_config?.stripe_enabled ?? false));
      formData.append("payment_provider", values.payment_config?.payment_provider || "CASH");
      formData.append("stripe_account_id", values.payment_config?.stripe_account_id || "");
      formData.append("paypal_client_id", values.payment_config?.paypal_client_id || "");
      formData.append("paypal_client_secret", values.payment_config?.paypal_client_secret || "");
      formData.append("paypal_sandbox_enabled", String(values.payment_config?.paypal_sandbox_enabled ?? true));
      formData.append("sells_alcohol", String(values.payment_config?.sells_alcohol ?? false));
      formData.append("feature_flags", JSON.stringify(values.feature_flags || {}));
      formData.append("ui_theme", JSON.stringify(values.ui_theme || {}));
      formData.append("appointment_mode", values.appointment_mode || "NONE");
      formData.append("appointment_provider_url", values.appointment_provider_url || "");
      formData.append("appointment_slot_minutes", String(values.appointment_slot_minutes ?? 90));
      formData.append("appointment_capacity", String(values.appointment_capacity ?? 0));
      formData.append("appointment_grace_minutes", String(values.appointment_grace_minutes ?? 30));
      formData.append("appointment_notify_phone", values.appointment_notify_phone || "");
      formData.append("handover_notify_phone", values.handover_notify_phone || "");
      formData.append("handover_timeout_minutes", String(values.handover_timeout_minutes ?? 60));
      formData.append("delivery_provider", values.delivery_provider || "NONE");
      formData.append("delivery_api_key", values.delivery_api_key || "");
      formData.append("delivery_client_id", values.delivery_client_id || "");
      formData.append("delivery_customer_id", values.delivery_customer_id || "");
      formData.append("delivery_webhook_secret", values.delivery_webhook_secret || "");
      formData.append("driver_notify_whatsapp", String(values.driver_notify_whatsapp ?? true));
      await api.patch("/api/menu/settings", formData, { headers: { "Content-Type": "multipart/form-data" } });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["settings"] });
      setStatusMessage({ type: "success", text: "Einstellungen gespeichert." });
    },
    onError: () => setStatusMessage({ type: "error", text: "Speichern fehlgeschlagen. Bitte erneut versuchen." }),
  });

  const paymentConfig = watch("payment_config");
  const deliveryProvider = watch("delivery_provider");
  const featureFlags = watch("feature_flags");
  const deliveryEnabled = featureFlags?.delivery !== false;
  const appointmentsEnabled = featureFlags?.appointments !== false;
  const inboxEnabled = featureFlags?.inbox !== false;
  const reportsEnabled = featureFlags?.reports !== false;
  const broadcastsEnabled = featureFlags?.broadcasts !== false;
  const templatesEnabled = featureFlags?.notifications_templates !== false;
  const botSimulatorEnabled = featureFlags?.bot_simulator !== false;
  const voiceAssistantEnabled = featureFlags?.voice_assistant !== false;
  const uiTheme = watch("ui_theme");
  const presetKey = (() => {
    if (!featureFlags) return "custom";
    const matches = (preset: Record<string, boolean>) =>
      Object.keys(preset).every((key) => (featureFlags?.[key] ?? true) === preset[key]);
    if (matches(FEATURE_PRESETS.lite)) return "lite";
    if (matches(FEATURE_PRESETS.pro)) return "pro";
    return "custom";
  })();

  useEffect(() => {
    if (data) {
      reset({
        ...data,
        minimum_order_eur: ((data.minimum_order_cents || 0) / 100).toFixed(2),
        delivery_fee_eur: ((data.delivery_fee_cents || 0) / 100).toFixed(2),
        feature_flags: data.feature_flags || {},
        ui_theme: data.ui_theme || {},
        voice_config: data.voice_config || {},
        appointment_mode: data.appointment_mode || "NONE",
        appointment_provider_url: data.appointment_provider_url || "",
        appointment_slot_minutes: data.appointment_slot_minutes ?? 90,
        appointment_capacity: data.appointment_capacity ?? 0,
        appointment_grace_minutes: data.appointment_grace_minutes ?? 30,
        appointment_notify_phone: data.appointment_notify_phone || "",
        delivery_provider: data.delivery_provider || "NONE",
        delivery_api_key: data.delivery_api_key || "",
        delivery_client_id: data.delivery_client_id || "",
        delivery_customer_id: data.delivery_customer_id || "",
        delivery_webhook_secret: data.delivery_webhook_secret || "",
        driver_notify_whatsapp: data.driver_notify_whatsapp ?? true,
        payment_config: {
          cash_enabled: true,
          card_at_door_enabled: false,
          paypal_enabled: false,
          stripe_enabled: false,
          payment_provider: "CASH",
          stripe_account_id: "",
          paypal_client_id: "",
          paypal_client_secret: "",
          paypal_sandbox_enabled: true,
          sells_alcohol: false,
          ...(data.payment_config || {}),
        },
      });
    }
  }, [data, reset]);
  useEffect(() => {
    if (!statusMessage) return;
    const timer = window.setTimeout(() => setStatusMessage(null), 3000);
    return () => window.clearTimeout(timer);
  }, [statusMessage]);
  useEffect(() => {
    if (!deliveryEnabled && activeTab === "delivery") {
      setActiveTab("general");
    }
  }, [deliveryEnabled, activeTab]);
  useEffect(() => {
    if (!appointmentsEnabled && activeTab === "appointments") {
      setActiveTab("general");
    }
  }, [appointmentsEnabled, activeTab]);
  useEffect(() => {
    if (
      !reportsEnabled &&
      !broadcastsEnabled &&
      !templatesEnabled &&
      !botSimulatorEnabled &&
      !voiceAssistantEnabled &&
      !inboxEnabled &&
      activeTab === "features"
    ) {
      setActiveTab("general");
    }
  }, [
    reportsEnabled,
    broadcastsEnabled,
    templatesEnabled,
    botSimulatorEnabled,
    voiceAssistantEnabled,
    inboxEnabled,
    activeTab,
  ]);
  useEffect(() => {
    if (!reportsEnabled && activeTab === "features") {
      setActiveTab("general");
    }
  }, [reportsEnabled, activeTab]);

  const onSubmit = (vals: SettingsForm) => {
    const primary = vals.ui_theme?.primary_color?.trim();
    const accent = vals.ui_theme?.accent_color?.trim();
    if ((primary && !HEX_COLOR_PATTERN.test(primary)) || (accent && !HEX_COLOR_PATTERN.test(accent))) {
      setStatusMessage({ type: "error", text: "Bitte gültige Hex-Farben angeben (z.B. #1e293b)." });
      return;
    }
    mutation.mutate(vals);
  };

  const handleDeliveryTest = async () => {
    setDeliveryTestLoading(true);
    try {
      const res = await api.post("/api/delivery/test");
      const message = res.data?.message || "Verbindung erfolgreich geprüft.";
      setStatusMessage({ type: "success", text: message });
    } catch (err: any) {
      const message =
        err?.response?.data?.detail || "Verbindung fehlgeschlagen. Bitte Daten prüfen.";
      setStatusMessage({ type: "error", text: message });
    } finally {
      setDeliveryTestLoading(false);
    }
  };

  const tabButton = (key: typeof activeTab, label: string) => (
    <Button key={key} size="sm" variant={activeTab === key ? "primary" : "secondary"} onClick={() => setActiveTab(key)}>
      {label}
    </Button>
  );

  return (
    <div className="space-y-6">
      <PageToolbar
        title="Einstellungen"
        subtitle="Konfiguration für Menü, Zahlungen, Termine und Automationen."
        filters={[
          <Button key="general" size="sm" variant={activeTab === "general" ? "primary" : "secondary"} onClick={() => setActiveTab("general")}>
            <SettingsIcon className="h-4 w-4 mr-2" />
            Allgemein
          </Button>,
          <Button key="payments" size="sm" variant={activeTab === "payments" ? "primary" : "secondary"} onClick={() => setActiveTab("payments")}>
            <CreditCard className="h-4 w-4 mr-2" />
            Zahlung
          </Button>,
          deliveryEnabled ? (
            <Button key="delivery" size="sm" variant={activeTab === "delivery" ? "primary" : "secondary"} onClick={() => setActiveTab("delivery")}>
              <Truck className="h-4 w-4 mr-2" />
              Lieferung
            </Button>
          ) : null,
          appointmentsEnabled ? (
            <Button key="appointments" size="sm" variant={activeTab === "appointments" ? "primary" : "secondary"} onClick={() => setActiveTab("appointments")}>
              <Calendar className="h-4 w-4 mr-2" />
              Termine
            </Button>
          ) : null,
          <Button key="handover" size="sm" variant={activeTab === "handover" ? "primary" : "secondary"} onClick={() => setActiveTab("handover")}>
            <Users className="h-4 w-4 mr-2" />
            Handover
          </Button>,
          <Button key="branding" size="sm" variant={activeTab === "branding" ? "primary" : "secondary"} onClick={() => setActiveTab("branding")}>
            <Palette className="h-4 w-4 mr-2" />
            Branding
          </Button>,
          reportsEnabled || broadcastsEnabled || templatesEnabled || botSimulatorEnabled || voiceAssistantEnabled || inboxEnabled ? (
            <Button key="features" size="sm" variant={activeTab === "features" ? "primary" : "secondary"} onClick={() => setActiveTab("features")}>
              <Layers className="h-4 w-4 mr-2" />
              Module
            </Button>
          ) : null,
        ]}
      />
      {statusMessage ? (
        <div
          className={
            "fixed bottom-6 right-6 z-50 rounded-xl px-4 py-3 text-sm shadow-lg " +
            (statusMessage.type === "success"
              ? "bg-emerald-600 text-white"
              : "bg-rose-600 text-white")
          }
        >
          {statusMessage.text}
        </div>
      ) : null}
      <form onSubmit={handleSubmit(onSubmit)} className="space-y-6">
        {activeTab === "general" ? (
          <Card>
          <CardHeader>
            <CardTitle>💬 Fragen & Antworten (Q&A)</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div>
              <label className="block text-sm font-bold mb-1">Öffnungszeiten</label>
              <Textarea {...register("opening_hours")} placeholder="z.B. Mo-Fr 11-22 Uhr, Sa 14-23 Uhr" />
              <p className="text-xs text-slate-500 mt-1">Antwort auf: "Wann habt ihr auf?"</p>
            </div>
            <div>
              <label className="block text-sm font-bold mb-1">Zahlungsmethoden (Text)</label>
              <Input {...register("payment_methods")} placeholder="z.B. Bar, EC-Karte, PayPal" />
              <p className="text-xs text-slate-500 mt-1">Antwort auf: "Kann ich mit Karte zahlen?"</p>
            </div>
            <div>
              <label className="block text-sm font-bold mb-1">Rechnungsadresse (Impressum)</label>
              <Textarea {...register("address_imprint")} placeholder="Rechtliche Adresse für Rechnungen" />
            </div>
            <div>
              <label className="block text-sm font-bold mb-1">WhatsApp Nummer (E.164)</label>
              <Input {...register("whatsapp_business_number")} placeholder="z.B. 49123456789" />
              <p className="text-xs text-slate-500 mt-1">
                Für die Shop-Weiterleitung via wa.me (ohne +, keine Leerzeichen).
              </p>
            </div>
            <div>
              <label className="block text-sm font-bold mb-1">Mindestbestellwert (EUR)</label>
              <Input type="number" step="0.01" {...register("minimum_order_eur")} placeholder="z.B. 15.00" />
              <p className="text-xs text-slate-500 mt-1">Gilt nur für Lieferung.</p>
            </div>
            <div>
              <label className="block text-sm font-bold mb-1">Liefergebühr (EUR)</label>
              <Input type="number" step="0.01" {...register("delivery_fee_eur")} placeholder="z.B. 2.50" />
            </div>
            <div>
              <label className="block text-sm font-bold mb-1">KI Persona</label>
              <Textarea {...register("ai_persona_instructions")} placeholder="Sei höflich und effizient." />
            </div>
            <div>
              <label className="block text-sm font-bold mb-1">Sprache (Locale)</label>
              <Input {...register("locale")} placeholder="de" />
              <p className="text-xs text-slate-500 mt-1">Z.B. de, en, tr</p>
            </div>
            <div>
              <label className="block text-sm font-bold mb-1">Antwortmodus</label>
              <select
                {...register("reply_mode")}
                className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm focus:border-slate-400 focus:outline-none"
                defaultValue="TEXT"
              >
                <option value="TEXT">Text (Standard)</option>
                <option value="VOICE">Sprachnachricht</option>
                <option value="BOTH">Text + Sprachnachricht</option>
              </select>
              <p className="text-xs text-slate-500 mt-1">Legt fest, ob der Bot als Audio antwortet.</p>
            </div>
            <div>
              <label className="block text-sm font-bold mb-1">MwSt.-Satz (%)</label>
              <Input type="number" step="0.1" {...register("vat_rate_percent", { valueAsNumber: true })} />
              <p className="text-xs text-slate-500 mt-1">Standard 19% (Deutschland).</p>
            </div>
          </CardContent>
        </Card>
        ) : null}

        {activeTab === "payments" ? (
          <Card>
          <CardHeader>
            <CardTitle>💳 Zahlungsmethoden</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <label className="flex items-center gap-2 text-sm font-medium">
              <input type="checkbox" {...register("payment_config.cash_enabled")} /> Barzahlung
            </label>
            <label className="flex items-center gap-2 text-sm font-medium">
              <input type="checkbox" {...register("payment_config.card_at_door_enabled")} /> Karte beim Fahrer (Terminal)
            </label>
            <label className="flex items-center gap-2 text-sm font-medium">
              <input type="checkbox" {...register("payment_config.stripe_enabled")} /> Online (Stripe: Apple Pay / Klarna / Karten)
            </label>
            <label className="flex items-center gap-2 text-sm font-medium">
              <input type="checkbox" {...register("payment_config.paypal_enabled")} /> Online (PayPal direkt)
            </label>
            <div>
              <label className="block text-xs font-semibold uppercase text-slate-500 mb-1">
                Bevorzugter Online-Anbieter
              </label>
              <select
                {...register("payment_config.payment_provider")}
                className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm focus:border-slate-400 focus:outline-none"
              >
                <option value="CASH">Nur Barzahlung</option>
                <option value="STRIPE">Stripe</option>
                <option value="PAYPAL">PayPal</option>
              </select>
            </div>
            {paymentConfig?.stripe_enabled && (
              <div className="space-y-2 rounded-2xl bg-slate-50 shadow-sm p-3">
                <Input {...register("payment_config.stripe_account_id")} placeholder="Stripe Connect Account ID" />
                <p className="text-xs text-slate-500">
                  Für Online-Zahlungen via Stripe (Connect).
                </p>
                <p className="text-xs text-slate-500">
                  Status:{" "}
                  <span className="font-semibold">
                    {paymentConfig?.stripe_account_id ? "Verbunden" : "Fehlt"}
                  </span>
                </p>
              </div>
            )}
            {paymentConfig?.paypal_enabled && (
              <div className="space-y-2 rounded-2xl bg-slate-50 shadow-sm p-3">
                <Input {...register("payment_config.paypal_client_id")} placeholder="PayPal Client ID" />
                <Input
                  {...register("payment_config.paypal_client_secret")}
                  placeholder="PayPal Client Secret"
                  type="password"
                />
                <label className="flex items-center gap-2 text-xs font-medium text-slate-600">
                  <input type="checkbox" {...register("payment_config.paypal_sandbox_enabled")} /> Sandbox aktiv (Test)
                </label>
                <p className="text-xs text-slate-500">
                  Status:{" "}
                  <span className="font-semibold">
                    {paymentConfig?.paypal_client_id && paymentConfig?.paypal_client_secret
                      ? "Verbunden"
                      : "Fehlt"}
                  </span>
                </p>
              </div>
            )}
            <label className="flex items-center gap-2 text-sm font-medium">
              <input type="checkbox" {...register("payment_config.sells_alcohol")} /> Alkohol im Sortiment (zeigt Ausweis-Hinweis)
            </label>
          </CardContent>
        </Card>
        ) : null}

        {deliveryEnabled && activeTab === "delivery" ? (
          <Card>
          <CardHeader>
            <CardTitle>🚚 Fahrer-Integration</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div>
              <label className="block text-sm font-bold mb-1">Anbieter</label>
              <select
                {...register("delivery_provider")}
                className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm focus:border-slate-400 focus:outline-none"
                defaultValue="NONE"
              >
                <option value="NONE">Keine Integration</option>
                <option value="UBER">Uber Direct</option>
                <option value="WOLT">Wolt Drive</option>
              </select>
              <p className="text-xs text-slate-500 mt-1">BYOK: Nutze deine eigenen API-Keys.</p>
            </div>

            {deliveryProvider === "UBER" ? (
              <div className="space-y-3 rounded-lg bg-slate-50 shadow-sm p-3">
                <Input {...register("delivery_client_id")} placeholder="Uber Client ID" />
                <Input type="password" {...register("delivery_api_key")} placeholder="Uber Client Secret" />
                <Input {...register("delivery_customer_id")} placeholder="Uber Customer ID" />
                <Input {...register("delivery_webhook_secret")} placeholder="Webhook Secret (optional)" />
                <p className="text-xs text-slate-500">
                  Daten aus dem Uber Direct Dashboard. Token wird serverseitig genutzt.
                </p>
              </div>
            ) : null}

            {deliveryProvider === "WOLT" ? (
              <div className="space-y-3 rounded-lg bg-slate-50 shadow-sm p-3">
                <Input {...register("delivery_customer_id")} placeholder="Wolt Venue ID" />
                <Input type="password" {...register("delivery_api_key")} placeholder="Wolt API Token" />
                <Input {...register("delivery_webhook_secret")} placeholder="Webhook Secret (optional)" />
                <p className="text-xs text-slate-500">Den Token bekommst du vom Wolt Account Manager.</p>
              </div>
            ) : null}

            <label className="flex items-center gap-2 text-sm font-medium">
              <input type="checkbox" {...register("driver_notify_whatsapp")} />
              Fahrer per WhatsApp benachrichtigen
            </label>
            <p className="text-xs text-slate-500">
              Sendet beim Zuweisen automatisch eine Nachricht mit Login-Link.
            </p>
            <div className="flex flex-wrap items-center gap-3">
              <Button asChild variant="secondary" size="sm">
                <a href="/driver/download" target="_blank" rel="noreferrer">
                  Fahrer-App Download
                </a>
              </Button>
              <span className="text-xs text-slate-500">
                APK fuer Android und TestFlight fuer iOS.
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <Button
                type="button"
                variant="outline"
                onClick={handleDeliveryTest}
                disabled={deliveryTestLoading || deliveryProvider === "NONE"}
              >
                {deliveryTestLoading ? "Prüfe Verbindung..." : "Verbindung testen"}
              </Button>
              <span className="text-xs text-slate-500">
                Testet, ob die Zugangsdaten gültig sind (ohne eine Lieferung zu erstellen).
              </span>
            </div>
          </CardContent>
        </Card>
        ) : null}

        {appointmentsEnabled && activeTab === "appointments" ? (
          <Card>
          <CardHeader>
            <CardTitle>📅 Termine & Reservierungen</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div>
              <label className="block text-sm font-bold mb-1">Buchungsmodus</label>
              <select
                {...register("appointment_mode")}
                className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm focus:border-slate-400 focus:outline-none"
                defaultValue="NONE"
              >
                <option value="NONE">Aus</option>
                <option value="LINK">Externer Link</option>
                <option value="REQUEST">Anfrage (Bestätigung nötig)</option>
                <option value="INSTANT">Sofort buchen (Slots)</option>
              </select>
              <p className="text-xs text-slate-500 mt-1">
                Für {vertical.appointmentLabel}. CTA: “{vertical.appointmentCta}”.
              </p>
            </div>
            <div>
              <label className="block text-sm font-bold mb-1">Buchungslink (extern)</label>
              <Input
                {...register("appointment_provider_url")}
                placeholder="https://..."
              />
              <p className="text-xs text-slate-500 mt-1">
                Wird für den externen Modus genutzt (Resmio, OpenTable, TheFork).
              </p>
            </div>
            <div>
              <label className="block text-sm font-bold mb-1">Benachrichtigungsnummer (WhatsApp)</label>
              <Input
                {...register("appointment_notify_phone")}
                placeholder="z.B. 49123456789"
              />
              <p className="text-xs text-slate-500 mt-1">
                Interne Nummer für Bestätigen/Ablehnen.
              </p>
            </div>
            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <label className="block text-sm font-bold mb-1">Slot-Dauer (Minuten)</label>
                <Input type="number" step="5" {...register("appointment_slot_minutes", { valueAsNumber: true })} />
                <p className="text-xs text-slate-500 mt-1">Standard für Sofort-Buchung.</p>
              </div>
              <div>
                <label className="block text-sm font-bold mb-1">Kapazität pro Slot</label>
                <Input type="number" step="1" {...register("appointment_capacity", { valueAsNumber: true })} />
                <p className="text-xs text-slate-500 mt-1">0 = unbegrenzt (oder Anfrage-Modus).</p>
              </div>
              <div>
                <label className="block text-sm font-bold mb-1">Vorlaufzeit (Minuten)</label>
                <Input type="number" step="5" {...register("appointment_grace_minutes", { valueAsNumber: true })} />
                <p className="text-xs text-slate-500 mt-1">Blockt kurzfristige Buchungen.</p>
              </div>
            </div>
          </CardContent>
        </Card>
        ) : null}

        {activeTab === "handover" ? (
          <Card>
          <CardHeader>
            <CardTitle>🧑‍💼 Human Handover</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div>
              <label className="block text-sm font-bold mb-1">Notfall-Nummer (WhatsApp)</label>
              <Input {...register("handover_notify_phone")} placeholder="z.B. 49123456789" />
              <p className="text-xs text-slate-500 mt-1">
                Wird benachrichtigt, wenn ein Kunde „Mensch/Hilfe“ schreibt.
              </p>
            </div>
            <div>
              <label className="block text-sm font-bold mb-1">Auto-Rückgabe an KI (Minuten)</label>
              <Input type="number" step="5" {...register("handover_timeout_minutes", { valueAsNumber: true })} />
              <p className="text-xs text-slate-500 mt-1">
                0 = kein automatisches Zurückschalten.
              </p>
            </div>
          </CardContent>
        </Card>
        ) : null}

        {activeTab === "branding" ? (
          <Card>
          <CardHeader>
            <CardTitle>🎨 Branding & Design</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-4 md:grid-cols-2">
            <div>
              <label className="block text-sm font-bold mb-1">Primärfarbe</label>
              <div className="flex items-center gap-3">
                <Input
                  {...register("ui_theme.primary_color", {
                    pattern: { value: HEX_COLOR_PATTERN, message: "Bitte eine gueltige Hex-Farbe angeben." },
                  })}
                  placeholder="#0ea5e9"
                />
                <span
                  className="h-6 w-6 rounded-full border border-slate-200"
                  style={{ backgroundColor: uiTheme?.primary_color || "#e2e8f0" }}
                />
              </div>
              {errors.ui_theme?.primary_color ? (
                <p className="text-xs text-rose-600 mt-1">{errors.ui_theme.primary_color.message}</p>
              ) : null}
              <p className="text-xs text-slate-500 mt-1">Wird für Highlights im Dashboard genutzt.</p>
            </div>
            <div>
              <label className="block text-sm font-bold mb-1">Akzentfarbe</label>
              <div className="flex items-center gap-3">
                <Input
                  {...register("ui_theme.accent_color", {
                    pattern: { value: HEX_COLOR_PATTERN, message: "Bitte eine gueltige Hex-Farbe angeben." },
                  })}
                  placeholder="#22c55e"
                />
                <span
                  className="h-6 w-6 rounded-full border border-slate-200"
                  style={{ backgroundColor: uiTheme?.accent_color || "#e2e8f0" }}
                />
              </div>
              <div className="mt-2 flex items-center gap-2 text-xs text-slate-500">
                <span
                  className="h-3 w-3 rounded-full border border-slate-300"
                  style={{ backgroundColor: uiTheme?.accent_color || uiTheme?.primary_color || "#3b82f6" }}
                />
                Sidebar Akzent-Vorschau
              </div>
              {errors.ui_theme?.accent_color ? (
                <p className="text-xs text-rose-600 mt-1">{errors.ui_theme.accent_color.message}</p>
              ) : null}
              <p className="text-xs text-slate-500 mt-1">Steuert aktive Menüpunkte und Buttons.</p>
            </div>
            <div className="md:col-span-2">
              <label className="block text-sm font-bold mb-1">Schriftfamilie</label>
              <Input {...register("ui_theme.font_family")} placeholder="z.B. 'Space Grotesk'" />
              <p className="text-xs text-slate-500 mt-1">Wird später für die gesamte UI genutzt.</p>
            </div>
            <div className="md:col-span-2 rounded-xl border border-dashed border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-700">
              <span className="text-xs uppercase tracking-wide text-slate-400">Vorschau</span>
              <p className="mt-2 text-base" style={{ fontFamily: uiTheme?.font_family || undefined }}>
                Beispieltext: Schnelle Bestellungen. Smarte Abläufe. Dein Stil.
              </p>
            </div>
            <div
              className="md:col-span-2 rounded-2xl bg-white shadow-sm p-4"
              style={{ fontFamily: uiTheme?.font_family || undefined }}
            >
              <span className="text-xs uppercase tracking-wide text-slate-400">Shop Vorschau</span>
              <div className="mt-3 rounded-2xl border border-slate-100 bg-[#f7f2eb] p-4">
                <div className="flex items-center justify-between">
                  <div>
                    <p
                      className="text-lg font-semibold"
                      style={{ color: uiTheme?.accent_color || uiTheme?.primary_color || "#2f1b12" }}
                    >
                      Restaurantname
                    </p>
                    <span className="inline-flex mt-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-100 text-emerald-700">
                      Geöffnet
                    </span>
                  </div>
                  <div
                    className="rounded-full px-3 py-1 text-xs font-semibold text-white"
                    style={{ backgroundColor: uiTheme?.accent_color || uiTheme?.primary_color || "#2f1b12" }}
                  >
                    Jetzt bestellen
                  </div>
                </div>
              </div>
            </div>
            <div className="md:col-span-2 rounded-2xl bg-white shadow-sm p-4">
              <span className="text-xs uppercase tracking-wide text-slate-400">Dashboard Vorschau</span>
              <div className="mt-3 rounded-2xl border border-slate-100 bg-slate-900 text-slate-100 overflow-hidden">
                <div className="px-4 py-3 border-b border-slate-800 text-sm font-semibold">
                  Admin Konsole
                </div>
                <div className="flex">
                  <div className="w-36 border-r border-slate-800 p-3 space-y-2 text-xs">
                    <div
                      className="rounded-md px-2 py-1 font-semibold text-white"
                      style={{ backgroundColor: uiTheme?.accent_color || uiTheme?.primary_color || "#3b82f6" }}
                    >
                      Live Orders
                    </div>
                    <div className="rounded-md px-2 py-1 text-slate-400">Speisekarte</div>
                    <div className="rounded-md px-2 py-1 text-slate-400">Berichte</div>
                  </div>
                  <div className="flex-1 p-3 bg-slate-950/40 text-xs text-slate-300">
                    Schnellansicht · Highlights
                  </div>
                </div>
              </div>
            </div>
          </CardContent>
        </Card>
        ) : null}

        {(reportsEnabled || broadcastsEnabled || templatesEnabled || botSimulatorEnabled || voiceAssistantEnabled || inboxEnabled) && activeTab === "features" ? (
          <Card>
          <CardHeader>
            <CardTitle>🧩 Module & Feature Flags</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setValue("feature_flags", { ...(featureFlags || {}), ...FEATURE_PRESETS.lite })}
              >
                Preset: Lite
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setValue("feature_flags", { ...(featureFlags || {}), ...FEATURE_PRESETS.pro })}
              >
                Preset: Pro
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => setValue("feature_flags", {})}
              >
                Zurücksetzen
              </Button>
              <span className="ml-auto rounded-full border border-slate-200 px-2 py-1 text-xs text-slate-600">
                Preset: {presetKey === "custom" ? "Custom" : presetKey === "lite" ? "Lite" : "Pro"}
              </span>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
              <div>
                <p className="text-sm font-semibold text-slate-800">Berichte</p>
                <p className="text-xs text-slate-500">Zeigt Auswertungen und Steuerberichte.</p>
              </div>
              <Checkbox
                checked={featureFlags?.reports ?? true}
                onCheckedChange={(checked) => setValue("feature_flags", { ...(featureFlags || {}), reports: checked })}
                className="h-5 w-5 accent-slate-900"
              />
            </div>
            <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
              <div>
                <p className="text-sm font-semibold text-slate-800">Termine</p>
                <p className="text-xs text-slate-500">Reservierungen / Buchungsanfragen.</p>
              </div>
              <Checkbox
                checked={featureFlags?.appointments ?? true}
                onCheckedChange={(checked) =>
                  setValue("feature_flags", { ...(featureFlags || {}), appointments: checked })
                }
                className="h-5 w-5 accent-slate-900"
              />
            </div>
            <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
              <div>
                <p className="text-sm font-semibold text-slate-800">Posteingang</p>
                <p className="text-xs text-slate-500">Chat-Übersicht & Human Handover.</p>
              </div>
              <Checkbox
                checked={featureFlags?.inbox ?? true}
                onCheckedChange={(checked) => setValue("feature_flags", { ...(featureFlags || {}), inbox: checked })}
                className="h-5 w-5 accent-slate-900"
              />
            </div>
            <div className="grid gap-3 md:grid-cols-2">
              <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
                <div>
                  <p className="text-sm font-semibold text-slate-800">Reports: Abgeschlossen</p>
                  <p className="text-xs text-slate-500">Liste der erledigten Bestellungen.</p>
                </div>
                <Checkbox
                  checked={featureFlags?.reports_done ?? true}
                  onCheckedChange={(checked) =>
                    setValue("feature_flags", { ...(featureFlags || {}), reports_done: checked })
                  }
                  className="h-5 w-5 accent-slate-900"
                />
              </div>
              <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
                <div>
                  <p className="text-sm font-semibold text-slate-800">Reports: Feedback</p>
                  <p className="text-xs text-slate-500">Bewertungen & Opt-out.</p>
                </div>
                <Checkbox
                  checked={featureFlags?.reports_feedback ?? true}
                  onCheckedChange={(checked) =>
                    setValue("feature_flags", { ...(featureFlags || {}), reports_feedback: checked })
                  }
                  className="h-5 w-5 accent-slate-900"
                />
              </div>
              <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
                <div>
                  <p className="text-sm font-semibold text-slate-800">Reports: Steuerbericht</p>
                  <p className="text-xs text-slate-500">MwSt.-Auswertung und Export.</p>
                </div>
                <Checkbox
                  checked={featureFlags?.reports_tax ?? true}
                  onCheckedChange={(checked) =>
                    setValue("feature_flags", { ...(featureFlags || {}), reports_tax: checked })
                  }
                  className="h-5 w-5 accent-slate-900"
                />
              </div>
            </div>
            <div className="grid gap-3 md:grid-cols-2">
              <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
                <div>
                  <p className="text-sm font-semibold text-slate-800">Reviews: Übersicht</p>
                  <p className="text-xs text-slate-500">Bewertungen & Filterliste.</p>
                </div>
                <Checkbox
                  checked={featureFlags?.reviews_list ?? true}
                  onCheckedChange={(checked) =>
                    setValue("feature_flags", { ...(featureFlags || {}), reviews_list: checked })
                  }
                  className="h-5 w-5 accent-slate-900"
                />
              </div>
              <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
                <div>
                  <p className="text-sm font-semibold text-slate-800">Reviews: Metriken</p>
                  <p className="text-xs text-slate-500">Sterne, Durchschnitt, Trends.</p>
                </div>
                <Checkbox
                  checked={featureFlags?.reviews_metrics ?? true}
                  onCheckedChange={(checked) =>
                    setValue("feature_flags", { ...(featureFlags || {}), reviews_metrics: checked })
                  }
                  className="h-5 w-5 accent-slate-900"
                />
              </div>
              <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
                <div>
                  <p className="text-sm font-semibold text-slate-800">Reviews: Opt-Outs</p>
                  <p className="text-xs text-slate-500">Marketing-Abmeldungen anzeigen.</p>
                </div>
                <Checkbox
                  checked={featureFlags?.reviews_optouts ?? true}
                  onCheckedChange={(checked) =>
                    setValue("feature_flags", { ...(featureFlags || {}), reviews_optouts: checked })
                  }
                  className="h-5 w-5 accent-slate-900"
                />
              </div>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
              <div>
                <p className="text-sm font-semibold text-slate-800">Broadcasts</p>
                <p className="text-xs text-slate-500">Kampagnen und WhatsApp-Massenversand.</p>
              </div>
              <Checkbox
                checked={featureFlags?.broadcasts ?? true}
                onCheckedChange={(checked) =>
                  setValue("feature_flags", { ...(featureFlags || {}), broadcasts: checked })
                }
                className="h-5 w-5 accent-slate-900"
              />
            </div>
            <div className="grid gap-3 md:grid-cols-2">
              <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
                <div>
                  <p className="text-sm font-semibold text-slate-800">Broadcasts: Erstellen</p>
                  <p className="text-xs text-slate-500">Neue Kampagnen anlegen.</p>
                </div>
                <Checkbox
                  checked={featureFlags?.broadcasts_create ?? true}
                  onCheckedChange={(checked) =>
                    setValue("feature_flags", { ...(featureFlags || {}), broadcasts_create: checked })
                  }
                  className="h-5 w-5 accent-slate-900"
                />
              </div>
              <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
                <div>
                  <p className="text-sm font-semibold text-slate-800">Broadcasts: Vorschau</p>
                  <p className="text-xs text-slate-500">Kosten & Empfänger anzeigen.</p>
                </div>
                <Checkbox
                  checked={featureFlags?.broadcasts_preview ?? true}
                  onCheckedChange={(checked) =>
                    setValue("feature_flags", { ...(featureFlags || {}), broadcasts_preview: checked })
                  }
                  className="h-5 w-5 accent-slate-900"
                />
              </div>
              <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
                <div>
                  <p className="text-sm font-semibold text-slate-800">Broadcasts: Versand</p>
                  <p className="text-xs text-slate-500">Kampagnen live senden.</p>
                </div>
                <Checkbox
                  checked={featureFlags?.broadcasts_send ?? true}
                  onCheckedChange={(checked) =>
                    setValue("feature_flags", { ...(featureFlags || {}), broadcasts_send: checked })
                  }
                  className="h-5 w-5 accent-slate-900"
                />
              </div>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
              <div>
                <p className="text-sm font-semibold text-slate-800">Feedback</p>
                <p className="text-xs text-slate-500">Bewertungen und Review-Ansicht.</p>
              </div>
              <Checkbox
                checked={featureFlags?.reviews ?? true}
                onCheckedChange={(checked) => setValue("feature_flags", { ...(featureFlags || {}), reviews: checked })}
                className="h-5 w-5 accent-slate-900"
              />
            </div>
            <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
              <div>
                <p className="text-sm font-semibold text-slate-800">Bot Simulator</p>
                <p className="text-xs text-slate-500">Interner Test-Chat für Teams.</p>
              </div>
              <Checkbox
                checked={featureFlags?.bot_simulator ?? true}
                onCheckedChange={(checked) =>
                  setValue("feature_flags", { ...(featureFlags || {}), bot_simulator: checked })
                }
                className="h-5 w-5 accent-slate-900"
              />
            </div>
            <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
              <div>
                <p className="text-sm font-semibold text-slate-800">Telefon-Assistent</p>
                <p className="text-xs text-slate-500">Voice AI im Dashboard steuern.</p>
              </div>
              <Checkbox
                checked={featureFlags?.voice_assistant ?? true}
                onCheckedChange={(checked) =>
                  setValue("feature_flags", { ...(featureFlags || {}), voice_assistant: checked })
                }
                className="h-5 w-5 accent-slate-900"
              />
            </div>
            <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
              <div>
                <p className="text-sm font-semibold text-slate-800">AI: Paraphrase</p>
                <p className="text-xs text-slate-500">Natürliche Status-Updates im Chat.</p>
              </div>
              <Checkbox
                checked={featureFlags?.llm_paraphrase ?? false}
                onCheckedChange={(checked) =>
                  setValue("feature_flags", { ...(featureFlags || {}), llm_paraphrase: checked })
                }
                className="h-5 w-5 accent-slate-900"
              />
            </div>
            <div className="grid gap-3 md:grid-cols-2">
              <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
                <div>
                  <p className="text-sm font-semibold text-slate-800">Live Orders</p>
                  <p className="text-xs text-slate-500">Kanban & Bestellübersicht.</p>
                </div>
                <Checkbox
                  checked={featureFlags?.orders ?? true}
                  onCheckedChange={(checked) => setValue("feature_flags", { ...(featureFlags || {}), orders: checked })}
                  className="h-5 w-5 accent-slate-900"
                />
              </div>
              <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
                <div>
                  <p className="text-sm font-semibold text-slate-800">Orders: Status ändern</p>
                  <p className="text-xs text-slate-500">Drag & Quick-Advance aktivieren.</p>
                </div>
                <Checkbox
                  checked={featureFlags?.orders_move_status ?? true}
                  onCheckedChange={(checked) =>
                    setValue("feature_flags", { ...(featureFlags || {}), orders_move_status: checked })
                  }
                  className="h-5 w-5 accent-slate-900"
                />
              </div>
            <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
              <div>
                <p className="text-sm font-semibold text-slate-800">Fahrer</p>
                <p className="text-xs text-slate-500">Fahrer-Login & Dispatch.</p>
              </div>
              <Checkbox
                checked={featureFlags?.drivers ?? true}
                onCheckedChange={(checked) =>
                  setValue("feature_flags", { ...(featureFlags || {}), drivers: checked })
                }
                className="h-5 w-5 accent-slate-900"
              />
            </div>
              <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
                <div>
                  <p className="text-sm font-semibold text-slate-800">Lieferung</p>
                  <p className="text-xs text-slate-500">Uber/Wolt Integration aktivieren.</p>
                </div>
                <Checkbox
                  checked={featureFlags?.delivery ?? true}
                  onCheckedChange={(checked) =>
                    setValue("feature_flags", { ...(featureFlags || {}), delivery: checked })
                  }
                  className="h-5 w-5 accent-slate-900"
                />
              </div>
              <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
                <div>
                  <p className="text-sm font-semibold text-slate-800">Speisekarte</p>
                  <p className="text-xs text-slate-500">Menüverwaltung & Import.</p>
                </div>
                <Checkbox
                  checked={featureFlags?.menu_manage ?? true}
                  onCheckedChange={(checked) =>
                    setValue("feature_flags", { ...(featureFlags || {}), menu_manage: checked })
                  }
                  className="h-5 w-5 accent-slate-900"
                />
              </div>
              <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
                <div>
                  <p className="text-sm font-semibold text-slate-800">Menu: Import/Upload</p>
                  <p className="text-xs text-slate-500">Bild/PDF Import freischalten.</p>
                </div>
                <Checkbox
                  checked={featureFlags?.menu_upload_csv ?? true}
                  onCheckedChange={(checked) =>
                    setValue("feature_flags", { ...(featureFlags || {}), menu_upload_csv: checked })
                  }
                  className="h-5 w-5 accent-slate-900"
                />
              </div>
              <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
                <div>
                  <p className="text-sm font-semibold text-slate-800">Einstellungen</p>
                  <p className="text-xs text-slate-500">Admin-Konfiguration & Regeln.</p>
                  <p className="text-xs text-amber-600">Hinweis: Aktiv lassen, sonst kein Zugriff.</p>
                </div>
                <Checkbox
                  checked={featureFlags?.settings_access ?? true}
                  onCheckedChange={(checked) =>
                    setValue("feature_flags", { ...(featureFlags || {}), settings_access: checked })
                  }
                  className="h-5 w-5 accent-slate-900"
                />
              </div>
              <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
                <div>
                  <p className="text-sm font-semibold text-slate-800">Templates</p>
                  <p className="text-xs text-slate-500">WhatsApp Vorlagen verwalten.</p>
                </div>
                <Checkbox
                  checked={featureFlags?.notifications_templates ?? true}
                  onCheckedChange={(checked) =>
                    setValue("feature_flags", { ...(featureFlags || {}), notifications_templates: checked })
                  }
                  className="h-5 w-5 accent-slate-900"
                />
              </div>
            </div>
          </CardContent>
        </Card>
        ) : null}

        <Button type="submit" size="lg" variant="primary" className="w-full" disabled={mutation.isPending}>
          {mutation.isPending ? "Speichere..." : "Speichern"}
        </Button>
      </form>
    </div>
  );
};
