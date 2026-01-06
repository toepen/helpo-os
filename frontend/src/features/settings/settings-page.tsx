import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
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
import { buildTestOrder, normalizePrintingConfig, printReceipt } from "@/lib/printing";
import { getFeatureFlagsForVertical } from "@/config/feature-flags";
import { getSettingsConfig, SettingsTabId } from "@/config/settings-config";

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
    requests: true,
    quotes: false,
    invoices: false,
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
    requests: true,
    quotes: false,
    invoices: false,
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

const TAB_ICONS: Record<SettingsTabId, typeof SettingsIcon> = {
  general: SettingsIcon,
  payments: CreditCard,
  delivery: Truck,
  appointments: Calendar,
  handover: Users,
  branding: Palette,
  features: Layers,
};

const CATEGORY_LABELS: Record<string, string> = {
  core: "Kernmodule",
  orders: "Orders",
  requests: "Anfragen",
  reports: "Berichte",
  broadcasts: "Broadcasts",
  reviews: "Feedback",
  templates: "Templates",
  automation: "Automation",
  delivery: "Lieferung",
  menu: "Speisekarte",
  voice: "Voice",
};

const CATEGORY_ORDER = [
  "core",
  "orders",
  "requests",
  "reports",
  "broadcasts",
  "reviews",
  "templates",
  "automation",
  "voice",
  "delivery",
  "menu",
];

const filterFeatureFlags = (values: Record<string, any> | undefined, allowedKeys: string[]) => {
  if (!values) return {};
  const allowed = new Set(allowedKeys);
  return Object.fromEntries(Object.entries(values).filter(([key]) => allowed.has(key)));
};

const VOICE_BLUEPRINT_OPTIONS: Record<string, { value: string; label: string }[]> = {
  gastro: [{ value: "GASTRO", label: "Gastronomie (Bestellung & Reservierung)" }],
  handwerk: [
    { value: "HANDWERK", label: "Handwerk (Anfrage & Rückruf)" },
    { value: "SERVICE", label: "Service (Anfrage & Termin)" },
  ],
  fahrschule: [{ value: "FAHRSCHULE", label: "Fahrschule (Info & Termin)" }],
};

const VOICE_POLICY_OPTIONS = [
  { value: "only_if_voice_in", label: "Nur wenn Kunde eine Sprachnachricht sendet" },
  { value: "always", label: "Immer als Sprachnachricht antworten" },
  { value: "never", label: "Nie als Sprachnachricht antworten" },
];

const VOICE_LINK_OPTIONS = [
  { value: "text_only", label: "Nur Text senden" },
  { value: "intro_then_link", label: "Kurzer Satz + Link" },
];

const VOICE_TOOL_SETS: Record<string, { id: string; label: string }[]> = {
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

export const SettingsPage = () => {
  const queryClient = useQueryClient();
  const { vertical, verticalId } = useVertical();
  const settingsConfig = useMemo(() => getSettingsConfig(verticalId), [verticalId]);
  const visibleFeatureFlags = useMemo(
    () => getFeatureFlagsForVertical(verticalId).filter((flag) => settingsConfig.featureFlags.includes(flag.id)),
    [verticalId, settingsConfig.featureFlags],
  );
  const {
    register,
    handleSubmit,
    reset,
    watch,
    setValue,
    formState: { errors },
  } = useForm<SettingsForm>();
  const messageStorageMode = watch("message_storage_mode") || "redacted";
  const messageRetentionDays = watch("message_retention_days") || 30;
  const [statusMessage, setStatusMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [deliveryTestLoading, setDeliveryTestLoading] = useState(false);
  const [waConnect, setWaConnect] = useState<{
    whatsapp_phone_id: string;
    whatsapp_waba_id: string;
    connected: boolean;
  }>({ whatsapp_phone_id: "", whatsapp_waba_id: "", connected: false });
  const [waSaving, setWaSaving] = useState(false);
  const [waTestPhone, setWaTestPhone] = useState("");
  const [waTestSending, setWaTestSending] = useState(false);
  const [waError, setWaError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<SettingsTabId>(settingsConfig.tabs[0]?.id || "general");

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
      formData.append("consent_policy_url", values.consent_policy_url || "");
      formData.append("consent_policy_version", values.consent_policy_version || "");
      formData.append("consent_require_whatsapp", String(values.consent_require_whatsapp ?? true));
      formData.append("consent_require_llm_text", String(values.consent_require_llm_text ?? true));
      formData.append("consent_require_llm_voice", String(values.consent_require_llm_voice ?? true));
      formData.append("consent_require_llm_vision", String(values.consent_require_llm_vision ?? true));
      formData.append("message_storage_mode", values.message_storage_mode || "redacted");
      formData.append("message_retention_days", String(values.message_retention_days ?? 30));
      const sanitizedFeatureFlags = filterFeatureFlags(values.feature_flags, settingsConfig.allowedFeatureFlags);
      formData.append("feature_flags", JSON.stringify(sanitizedFeatureFlags));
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
  const ownerSummaryMode = watch("voice_config.owner_summary_mode") || "TEXT";
  const ownerSummaryEmergencyOnly = watch("voice_config.owner_summary_emergency_only") ?? true;
  const whatsappBusinessNumber = watch("whatsapp_business_number");
  const deliveryEnabled = featureFlags?.delivery !== false;
  const appointmentsEnabled = featureFlags?.appointments !== false;
  const uiTheme = watch("ui_theme");
  const embeddedSignupUrl = import.meta.env.VITE_WHATSAPP_EMBEDDED_SIGNUP_URL;
  const waOpenLink = useMemo(() => {
    const raw = (whatsappBusinessNumber || "").trim();
    const digits = raw.replace(/[^\d]/g, "");
    if (!digits) return "";
    return `https://wa.me/${digits}`;
  }, [whatsappBusinessNumber]);
  const presetKey = (() => {
    if (!featureFlags) return "custom";
    const matches = (preset: Record<string, boolean>) => {
      const filteredPreset = filterFeatureFlags(preset, settingsConfig.allowedFeatureFlags);
      return Object.keys(filteredPreset).every((key) => (featureFlags?.[key] ?? true) === filteredPreset[key]);
    };
    if (matches(FEATURE_PRESETS.lite)) return "lite";
    if (matches(FEATURE_PRESETS.pro)) return "pro";
    return "custom";
  })();

  const availableTabs = useMemo(() => {
    return settingsConfig.tabs.filter((tab) => {
      if (!tab.requiresFlag) return true;
      return (featureFlags?.[tab.requiresFlag] ?? true) !== false;
    });
  }, [settingsConfig.tabs, featureFlags]);

  const sectionsForTab = useMemo(() => {
    return new Set(settingsConfig.sectionsByTab[activeTab] || []);
  }, [settingsConfig.sectionsByTab, activeTab]);

  const featureFlagsByCategory = useMemo(() => {
    return visibleFeatureFlags.reduce<Record<string, typeof visibleFeatureFlags>>((acc, flag) => {
      acc[flag.category] = acc[flag.category] || [];
      acc[flag.category].push(flag);
      return acc;
    }, {});
  }, [visibleFeatureFlags]);

  const applyPreset = (preset: Record<string, boolean>) => {
    const filteredPreset = filterFeatureFlags(preset, settingsConfig.allowedFeatureFlags);
    setValue("feature_flags", { ...(featureFlags || {}), ...filteredPreset });
  };

  const getFlagValue = (flagId: string) => {
    const current = featureFlags?.[flagId];
    if (current === undefined) {
      return flagId === "quotes" || flagId === "invoices" ? false : true;
    }
    return current;
  };

  useEffect(() => {
    if (data) {
      const baseFeatureFlags = {
        printing_enabled: false,
        printing_auto: false,
        printing_on_accept: false,
        printing_provider: "rawbt",
        printing_paper_width: "58mm",
        printing_show_phone: true,
        printing_header: "",
        orders_auto_archive_enabled: true,
        orders_grace_hours: 4,
        orders_new_unpaid_ttl_hours: 8,
        orders_archive_action: "CANCELLED",
        requests: data.feature_flags?.requests ?? true,
        quotes: data.feature_flags?.quotes ?? false,
        invoices: data.feature_flags?.invoices ?? false,
        ...(data.feature_flags || {}),
      };
      const sanitizedFeatureFlags = filterFeatureFlags(baseFeatureFlags, settingsConfig.allowedFeatureFlags);
      reset({
        ...data,
        minimum_order_eur: ((data.minimum_order_cents || 0) / 100).toFixed(2),
        delivery_fee_eur: ((data.delivery_fee_cents || 0) / 100).toFixed(2),
        feature_flags: sanitizedFeatureFlags,
        ui_theme: data.ui_theme || {},
        voice_config: {
          owner_summary_mode: "TEXT",
          owner_summary_emergency_only: true,
          ...(data.voice_config || {}),
        },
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
        consent_policy_url: data.consent_policy_url || "",
        consent_policy_version: data.consent_policy_version || "",
        consent_require_whatsapp: data.consent_require_whatsapp ?? true,
        consent_require_llm_text: data.consent_require_llm_text ?? true,
        consent_require_llm_voice: data.consent_require_llm_voice ?? true,
        consent_require_llm_vision: data.consent_require_llm_vision ?? true,
        message_storage_mode: data.message_storage_mode || "redacted",
        message_retention_days: data.message_retention_days ?? 30,
      });
    }
  }, [data, reset]);
  useEffect(() => {
    if (!statusMessage) return;
    const timer = window.setTimeout(() => setStatusMessage(null), 3000);
    return () => window.clearTimeout(timer);
  }, [statusMessage]);

  useEffect(() => {
    api
      .get("/api/whatsapp/connect")
      .then((res) => {
        const payload = res.data || {};
        setWaConnect({
          whatsapp_phone_id: payload.whatsapp_phone_id || "",
          whatsapp_waba_id: payload.whatsapp_waba_id || "",
          connected: Boolean(payload.connected),
        });
      })
      .catch(() => {
        // optional: ignore if not available
      });
  }, []);
  useEffect(() => {
    if (!availableTabs.find((tab) => tab.id === activeTab)) {
      setActiveTab(availableTabs[0]?.id || "general");
    }
  }, [availableTabs, activeTab]);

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

  return (
    <div className="space-y-6">
      <PageToolbar
        title="Einstellungen"
        subtitle={settingsConfig.subtitle}
        filters={availableTabs.map((tab) => {
          const Icon = TAB_ICONS[tab.id] || SettingsIcon;
          return (
            <Button
              key={tab.id}
              size="sm"
              variant={activeTab === tab.id ? "primary" : "secondary"}
              onClick={() => setActiveTab(tab.id)}
            >
              <Icon className="h-4 w-4 mr-2" />
              {tab.label}
            </Button>
          );
        })}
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
            <CardTitle>Grunddaten</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {sectionsForTab.has("general_basic") ? (
              <>
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
                  <span>Diese Angaben werden automatisch in der Wissensbasis genutzt.</span>
                  <Button asChild size="sm" variant="outline">
                    <Link to="/dashboard/faq">Wissensbasis öffnen</Link>
                  </Button>
                </div>
                <div>
                  <label className="block text-sm font-bold mb-1">Öffnungszeiten</label>
                  <Textarea {...register("opening_hours")} placeholder="z.B. Mo-Fr 11-22 Uhr, Sa 14-23 Uhr" />
                  <p className="text-xs text-slate-500 mt-1">Wird automatisch beantwortet.</p>
                </div>
              </>
            ) : null}
            {sectionsForTab.has("general_payment_methods") ? (
              <div>
                <label className="block text-sm font-bold mb-1">Zahlungsmethoden (Text)</label>
                <Input {...register("payment_methods")} placeholder="z.B. Bar, EC-Karte, PayPal" />
                <p className="text-xs text-slate-500 mt-1">Wird automatisch beantwortet.</p>
              </div>
            ) : null}
            {sectionsForTab.has("general_imprint") ? (
              <div>
                <label className="block text-sm font-bold mb-1">Rechnungsadresse (Impressum)</label>
                <Textarea {...register("address_imprint")} placeholder="Rechtliche Adresse für Rechnungen" />
              </div>
            ) : null}
            {sectionsForTab.has("general_whatsapp") ? (
              <>
                <div>
                  <label className="block text-sm font-bold mb-1">WhatsApp Nummer (E.164)</label>
                  <Input {...register("whatsapp_business_number")} placeholder="z.B. 49123456789" />
                  <p className="text-xs text-slate-500 mt-1">
                    Für die Shop-Weiterleitung via wa.me (ohne +, keine Leerzeichen).
                  </p>
                </div>
                <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <p className="text-sm font-bold text-slate-900">WhatsApp Cloud API Verbindung</p>
                      <p className="text-xs text-slate-500">Erforderlich für automatische Antworten & Bestellungen.</p>
                    </div>
                    <span
                      className={
                        "rounded-full px-3 py-1 text-[11px] font-semibold " +
                        (waConnect.connected
                          ? "bg-emerald-100 text-emerald-700"
                          : "bg-amber-100 text-amber-700")
                      }
                    >
                      {waConnect.connected ? "Verbunden" : "Nicht verbunden"}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    {embeddedSignupUrl ? (
                      <a
                        href={embeddedSignupUrl}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center rounded-full border border-[color:var(--accent-200)] bg-[color:var(--accent-50)] px-3 py-1 text-xs font-semibold text-[color:var(--accent-700)] hover:underline"
                      >
                        Cloud API verbinden (Meta)
                      </a>
                    ) : null}
                    <a
                      href={waOpenLink || "#"}
                      target="_blank"
                      rel="noreferrer"
                      className={`inline-flex items-center rounded-full border px-3 py-1 text-xs font-semibold ${
                        waOpenLink
                          ? "border-slate-200 bg-white text-slate-700 hover:underline"
                          : "border-slate-100 bg-slate-100 text-slate-400 pointer-events-none"
                      }`}
                    >
                      WhatsApp Business öffnen
                    </a>
                  </div>
                  <p className="text-xs text-slate-500">
                    Cloud API braucht den Meta‑Signup. Der WhatsApp‑Link öffnet nur den Chat (Fallback‑Setup bleibt in der App).
                  </p>
                  <div className="grid gap-3 md:grid-cols-2">
                    <div>
                      <label className="block text-xs font-semibold uppercase text-slate-500 mb-1">Phone Number ID</label>
                      <Input
                        value={waConnect.whatsapp_phone_id}
                        onChange={(e) => setWaConnect((prev) => ({ ...prev, whatsapp_phone_id: e.target.value }))}
                        placeholder="z.B. 123456789012345"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold uppercase text-slate-500 mb-1">WABA ID</label>
                      <Input
                        value={waConnect.whatsapp_waba_id}
                        onChange={(e) => setWaConnect((prev) => ({ ...prev, whatsapp_waba_id: e.target.value }))}
                        placeholder="z.B. 987654321098765"
                      />
                    </div>
                  </div>
                  {waError ? <p className="text-xs text-rose-600">{waError}</p> : null}
                  <div>
                    <Button
                      type="button"
                      size="sm"
                      disabled={waSaving || !waConnect.whatsapp_phone_id}
                      onClick={async () => {
                        try {
                          setWaSaving(true);
                          setWaError(null);
                          const res = await api.post("/api/whatsapp/connect", {
                            whatsapp_phone_id: waConnect.whatsapp_phone_id,
                            whatsapp_waba_id: waConnect.whatsapp_waba_id || null,
                          });
                          setWaConnect((prev) => ({
                            ...prev,
                            connected: Boolean(res.data?.connected),
                          }));
                          setStatusMessage({ type: "success", text: "WhatsApp Verbindung gespeichert." });
                        } catch (err: any) {
                          setWaError(err?.response?.data?.detail || "Verbindung fehlgeschlagen.");
                        } finally {
                          setWaSaving(false);
                        }
                      }}
                    >
                      {waSaving ? "Speichern..." : "Verbindung speichern"}
                    </Button>
                  </div>
                  <div className="rounded-xl border border-slate-200 bg-white p-3 space-y-2">
                    <p className="text-xs font-semibold text-slate-600">Verbindung testen</p>
                    <div className="flex flex-wrap gap-2">
                      <Input
                        value={waTestPhone}
                        onChange={(e) => setWaTestPhone(e.target.value)}
                        placeholder="Testnummer (E.164, z.B. 49123456789)"
                      />
                      <Button
                        type="button"
                        size="sm"
                        disabled={waTestSending || !waTestPhone}
                        onClick={async () => {
                          try {
                            setWaTestSending(true);
                            setWaError(null);
                            await api.post("/api/whatsapp/connect/test", { phone: waTestPhone });
                            setStatusMessage({ type: "success", text: "Testnachricht gesendet." });
                          } catch (err: any) {
                            setWaError(err?.response?.data?.detail || "Test fehlgeschlagen.");
                          } finally {
                            setWaTestSending(false);
                          }
                        }}
                      >
                        {waTestSending ? "Sende..." : "Test senden"}
                      </Button>
                    </div>
                  </div>
                </div>
              </>
            ) : null}
            {sectionsForTab.has("general_consent") ? (
              <div className="rounded-2xl border border-slate-200 bg-white p-4 space-y-3">
                <div>
                  <p className="text-sm font-bold text-slate-900">Datenschutz & Einwilligung</p>
                  <p className="text-xs text-slate-500">
                    Kund:innen muessen vor KI-Antworten zustimmen. Standard: WhatsApp + KI (Text, Sprache, Bilder).
                  </p>
                </div>
                <div className="grid gap-3 md:grid-cols-2">
                  <div>
                    <label className="block text-xs font-semibold uppercase text-slate-500 mb-1">Datenschutz-URL</label>
                    <Input {...register("consent_policy_url")} placeholder="https://deine-domain.de/datenschutz" />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold uppercase text-slate-500 mb-1">Version</label>
                    <Input {...register("consent_policy_version")} placeholder="v1" />
                  </div>
                </div>
                <div className="grid gap-2 md:grid-cols-2">
                  <label className="flex items-center gap-2 text-sm font-medium">
                    <input type="checkbox" {...register("consent_require_whatsapp")} />
                    WhatsApp Verarbeitung erfordert Opt-in
                  </label>
                  <label className="flex items-center gap-2 text-sm font-medium">
                    <input type="checkbox" {...register("consent_require_llm_text")} />
                    KI-Text erfordert Opt-in
                  </label>
                  <label className="flex items-center gap-2 text-sm font-medium">
                    <input type="checkbox" {...register("consent_require_llm_voice")} />
                    KI-Sprache erfordert Opt-in
                  </label>
                  <label className="flex items-center gap-2 text-sm font-medium">
                    <input type="checkbox" {...register("consent_require_llm_vision")} />
                    KI-Vision erfordert Opt-in
                  </label>
                </div>
                <p className="text-[11px] text-slate-500">
                  {vertical?.id === "gastro"
                    ? "Tipp: Ohne Einwilligung senden wir nur den Speisekarten-Link."
                    : "Tipp: Ohne Einwilligung senden wir nur neutrale Infos ohne KI-Antworten."}
                </p>
              </div>
            ) : null}
            {sectionsForTab.has("general_inbox_privacy") ? (
              <div className="rounded-2xl border border-slate-200 bg-white p-4 space-y-3">
                <div>
                  <p className="text-sm font-bold text-slate-900">Posteingang & Speicherung</p>
                  <p className="text-xs text-slate-500">
                    Damit der Posteingang nutzbar bleibt, speichern wir Nachrichten kurzzeitig. Kontakt‑Daten bleiben
                    sichtbar, Inhalte werden standardmässig maskiert.
                  </p>
                </div>
                <div className="grid gap-3 md:grid-cols-2">
                  <div>
                    <label className="block text-xs font-semibold uppercase text-slate-500 mb-1">
                      Speicher-Modus
                    </label>
                    <select
                      {...register("message_storage_mode")}
                      className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm"
                    >
                      <option value="redacted">Empfohlen: Maskiert speichern</option>
                      <option value="metadata_only">Nur Metadaten (kein Text)</option>
                      <option value="full">Volltext speichern (nur wenn nötig)</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold uppercase text-slate-500 mb-1">
                      Speicherfrist (Tage)
                    </label>
                    <Input
                      type="number"
                      min={1}
                      max={365}
                      {...register("message_retention_days", { valueAsNumber: true })}
                    />
                    <p className="text-[11px] text-slate-500 mt-1">Empfehlung: 30 Tage.</p>
                  </div>
                </div>
                <div className="text-[11px] text-slate-500">
                  Aktuell:{" "}
                  <span className="font-semibold text-slate-700">
                    {messageStorageMode === "metadata_only"
                      ? "Nur Metadaten"
                      : messageStorageMode === "full"
                        ? "Volltext"
                        : "Maskiert"}
                  </span>
                  {" · "}
                  {messageRetentionDays} Tage
                </div>
              </div>
            ) : null}
            {sectionsForTab.has("general_delivery_fees") ? (
              <>
                <div>
                  <label className="block text-sm font-bold mb-1">Mindestbestellwert (EUR)</label>
                  <Input type="number" step="0.01" {...register("minimum_order_eur")} placeholder="z.B. 15.00" />
                  <p className="text-xs text-slate-500 mt-1">Gilt nur für Lieferung.</p>
                </div>
                <div>
                  <label className="block text-sm font-bold mb-1">Liefergebühr (EUR)</label>
                  <Input type="number" step="0.01" {...register("delivery_fee_eur")} placeholder="z.B. 2.50" />
                </div>
              </>
            ) : null}
            {sectionsForTab.has("general_orders_archive") ? (
              <div className="rounded-2xl border border-slate-200 bg-white p-4 space-y-3">
                <div>
                  <p className="text-sm font-bold text-slate-900">Automatisch archivieren</p>
                  <p className="text-xs text-slate-500">Räumt alte Bestellungen nach der Zeit automatisch weg.</p>
                </div>
                <label className="flex items-center gap-2 text-sm font-medium">
                  <input type="checkbox" {...register("feature_flags.orders_auto_archive_enabled")} />
                  Auto‑Archivierung aktiv
                </label>
                <div className="grid gap-3 md:grid-cols-3">
                  <div>
                    <label className="block text-xs font-semibold uppercase text-slate-500 mb-1">Nachlieferung (Std.)</label>
                    <Input
                      type="number"
                      step="1"
                      {...register("feature_flags.orders_grace_hours", { valueAsNumber: true })}
                    />
                    <p className="text-[11px] text-slate-500 mt-1">Wie lange nach Wunschzeit sichtbar.</p>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold uppercase text-slate-500 mb-1">
                      Neue unbezahlt (Std.)
                    </label>
                    <Input
                      type="number"
                      step="1"
                      {...register("feature_flags.orders_new_unpaid_ttl_hours", { valueAsNumber: true })}
                    />
                    <p className="text-[11px] text-slate-500 mt-1">Nur wenn kein Wunschzeitpunkt gesetzt.</p>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold uppercase text-slate-500 mb-1">Aktion</label>
                    <select
                      {...register("feature_flags.orders_archive_action")}
                      className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm focus:border-slate-400 focus:outline-none"
                    >
                      <option value="CANCELLED">Stornieren</option>
                      <option value="DONE">Als erledigt</option>
                    </select>
                  </div>
                </div>
              </div>
            ) : null}
            {sectionsForTab.has("general_ai_persona") ? (
              <div>
                <label className="block text-sm font-bold mb-1">KI Persona</label>
                <Textarea {...register("ai_persona_instructions")} placeholder="Sei höflich und effizient." />
              </div>
            ) : null}
            {sectionsForTab.has("general_locale") ? (
              <div>
                <label className="block text-sm font-bold mb-1">Sprache (Locale)</label>
                <Input {...register("locale")} placeholder="de" />
                <p className="text-xs text-slate-500 mt-1">Z.B. de, en, tr</p>
              </div>
            ) : null}
            {sectionsForTab.has("general_reply_mode") ? (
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
            ) : null}
            {sectionsForTab.has("general_vat") ? (
              <div>
                <label className="block text-sm font-bold mb-1">MwSt.-Satz (%)</label>
                <Input type="number" step="0.1" {...register("vat_rate_percent", { valueAsNumber: true })} />
                <p className="text-xs text-slate-500 mt-1">Standard 19% (Deutschland).</p>
              </div>
            ) : null}
            {sectionsForTab.has("general_printing") ? (
              <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-sm font-bold">Bon & Drucker</p>
                    <p className="text-xs text-slate-500">Küchenbon für Fahrer & Bonpflicht.</p>
                  </div>
                  <label className="flex items-center gap-2 text-xs font-semibold text-slate-600">
                    <input type="checkbox" {...register("feature_flags.printing_enabled")} />
                    Aktiv
                  </label>
                </div>
                <div>
                  <label className="block text-xs font-semibold uppercase text-slate-500 mb-1">Drucker-Modus</label>
                  <select
                    {...register("feature_flags.printing_provider")}
                    className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm focus:border-slate-400 focus:outline-none"
                  >
                    <option value="rawbt">Android + RawBT (empfohlen)</option>
                    <option value="browser">Browser drucken</option>
                  </select>
                  <p className="text-xs text-slate-500 mt-1">RawBT nutzt Android-Intent und druckt sofort.</p>
                </div>
                <div className="grid gap-3 md:grid-cols-2">
                  <div>
                    <label className="block text-xs font-semibold uppercase text-slate-500 mb-1">Papierbreite</label>
                    <select
                      {...register("feature_flags.printing_paper_width")}
                      className="w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm focus:border-slate-400 focus:outline-none"
                    >
                      <option value="58mm">58mm (Standard)</option>
                      <option value="80mm">80mm (breit)</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold uppercase text-slate-500 mb-1">Bon Titel</label>
                    <Input {...register("feature_flags.printing_header")} placeholder="z.B. Ali's Imbiss" />
                  </div>
                </div>
                <div className="grid gap-3 md:grid-cols-2">
                  <label className="flex items-center gap-2 text-sm font-medium">
                    <input type="checkbox" {...register("feature_flags.printing_auto")} />
                    Auto-Druck bei neuen Bestellungen
                  </label>
                  <label className="flex items-center gap-2 text-sm font-medium">
                    <input type="checkbox" {...register("feature_flags.printing_show_phone")} />
                    Kundentelefon anzeigen
                  </label>
                </div>
                <label className="flex items-center gap-2 text-sm font-medium">
                  <input type="checkbox" {...register("feature_flags.printing_on_accept")} />
                  Beim Annehmen drucken (Kitchen Screen)
                </label>
                <div className="flex flex-wrap gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => {
                      const config = normalizePrintingConfig(watch("feature_flags") || {});
                      printReceipt(
                        buildTestOrder(),
                        {
                          ...config,
                          imprintText: watch("address_imprint") || "",
                          vatRate: watch("vat_rate_percent") || 19,
                        },
                      );
                    }}
                  >
                    Testdruck
                  </Button>
                  <Button type="button" variant="ghost" onClick={() => window.location.assign("/dashboard/printing")}>
                    Drucker einrichten
                  </Button>
                  <div className="text-xs text-slate-500">
                    Für Android: RawBT installieren und Bluetooth-Drucker koppeln.
                  </div>
                </div>
              </div>
            ) : null}
          </CardContent>
        </Card>
        ) : null}

        {activeTab === "payments" && sectionsForTab.has("payments_methods") ? (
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

        {activeTab === "delivery" && deliveryEnabled && sectionsForTab.has("delivery_integration") ? (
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

        {activeTab === "appointments" && appointmentsEnabled && sectionsForTab.has("appointments_config") ? (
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

        {activeTab === "handover" && sectionsForTab.has("handover_config") ? (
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
            <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
              <div>
                <p className="text-sm font-semibold text-slate-800">Owner‑Summary als Sprachnachricht</p>
                <p className="text-xs text-slate-500">Standard bleibt Text; Voice ist optional.</p>
              </div>
              <Checkbox
                checked={ownerSummaryMode === "VOICE"}
                onCheckedChange={(checked) =>
                  setValue("voice_config.owner_summary_mode", checked ? "VOICE" : "TEXT")
                }
                className="h-5 w-5 accent-slate-900"
              />
            </div>
            <div className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
              <div>
                <p className="text-sm font-semibold text-slate-800">Nur bei Notfällen</p>
                <p className="text-xs text-slate-500">Voice‑Summary nur bei hoher Dringlichkeit.</p>
              </div>
              <Checkbox
                checked={ownerSummaryEmergencyOnly}
                onCheckedChange={(checked) =>
                  setValue("voice_config.owner_summary_emergency_only", Boolean(checked))
                }
                className="h-5 w-5 accent-slate-900"
              />
            </div>
          </CardContent>
        </Card>
        ) : null}

        {activeTab === "branding" && sectionsForTab.has("branding_config") ? (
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

        {activeTab === "features" && sectionsForTab.has("feature_flags") ? (
          <Card>
          <CardHeader>
            <CardTitle>🧩 Module & Feature Flags</CardTitle>
          </CardHeader>
          <CardContent className="space-y-6">
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => applyPreset(FEATURE_PRESETS.lite)}
              >
                Preset: Lite
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => applyPreset(FEATURE_PRESETS.pro)}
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
            {CATEGORY_ORDER.map((category) => {
              const flags = featureFlagsByCategory[category] || [];
              if (!flags.length) return null;
              return (
                <div key={category} className="space-y-3">
                  <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                    {CATEGORY_LABELS[category] || category}
                  </p>
                  {flags.map((flag) => (
                    <div key={flag.id} className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
                      <div>
                        <p className="text-sm font-semibold text-slate-800">{flag.label}</p>
                        <p className="text-xs text-slate-500">{flag.description}</p>
                        {flag.id === "settings_access" ? (
                          <p className="text-xs text-amber-600">Hinweis: Aktiv lassen, sonst kein Zugriff.</p>
                        ) : null}
                      </div>
                      <Checkbox
                        checked={getFlagValue(flag.id)}
                        onCheckedChange={(checked) =>
                          setValue("feature_flags", { ...(featureFlags || {}), [flag.id]: checked })
                        }
                        className="h-5 w-5 accent-slate-900"
                      />
                    </div>
                  ))}
                </div>
              );
            })}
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
