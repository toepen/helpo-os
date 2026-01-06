import type { VerticalId } from "@/config/verticals";
import type { FeatureFlagId } from "@/config/feature-flags";

export type SettingsTabId =
  | "general"
  | "payments"
  | "delivery"
  | "appointments"
  | "handover"
  | "branding"
  | "features";

export type SettingsSectionId =
  | "general_basic"
  | "general_payment_methods"
  | "general_imprint"
  | "general_whatsapp"
  | "general_consent"
  | "general_inbox_privacy"
  | "general_delivery_fees"
  | "general_orders_archive"
  | "general_ai_persona"
  | "general_locale"
  | "general_reply_mode"
  | "general_vat"
  | "general_printing"
  | "payments_methods"
  | "delivery_integration"
  | "appointments_config"
  | "handover_config"
  | "branding_config"
  | "feature_flags";

export type SettingsTabConfig = {
  id: SettingsTabId;
  label: string;
  requiresFlag?: FeatureFlagId;
};

export type SettingsConfig = {
  subtitle: string;
  tabs: SettingsTabConfig[];
  sectionsByTab: Partial<Record<SettingsTabId, SettingsSectionId[]>>;
  featureFlags: FeatureFlagId[];
  allowedFeatureFlags: string[];
};

const BASE_TABS: SettingsTabConfig[] = [
  { id: "general", label: "Allgemein" },
  { id: "appointments", label: "Termine", requiresFlag: "appointments" },
  { id: "handover", label: "Handover" },
  { id: "branding", label: "Branding" },
  { id: "features", label: "Module" },
];

export const SETTINGS_CONFIG: Record<VerticalId, SettingsConfig> = {
  gastro: {
    subtitle: "Konfiguration für Menü, Zahlungen, Termine und Automationen.",
    tabs: [
      { id: "general", label: "Allgemein" },
      { id: "payments", label: "Zahlung" },
      { id: "delivery", label: "Lieferung", requiresFlag: "delivery" },
      { id: "appointments", label: "Termine", requiresFlag: "appointments" },
      { id: "handover", label: "Handover" },
      { id: "branding", label: "Branding" },
      { id: "features", label: "Module" },
    ],
    sectionsByTab: {
      general: [
        "general_basic",
        "general_payment_methods",
        "general_imprint",
        "general_whatsapp",
        "general_consent",
        "general_inbox_privacy",
        "general_delivery_fees",
        "general_orders_archive",
        "general_ai_persona",
        "general_locale",
        "general_reply_mode",
        "general_vat",
        "general_printing",
      ],
      payments: ["payments_methods"],
      delivery: ["delivery_integration"],
      appointments: ["appointments_config"],
      handover: ["handover_config"],
      branding: ["branding_config"],
      features: ["feature_flags"],
    },
    featureFlags: [
      "settings_access",
      "inbox",
      "orders",
      "orders_move_status",
      "appointments",
      "reports",
      "reports_done",
      "reports_feedback",
      "reports_tax",
      "broadcasts",
      "broadcasts_create",
      "broadcasts_preview",
      "broadcasts_send",
      "reviews",
      "reviews_list",
      "reviews_metrics",
      "reviews_optouts",
      "notifications_templates",
      "bot_simulator",
      "llm_paraphrase",
      "voice_assistant",
      "drivers",
      "delivery",
      "menu_manage",
      "menu_upload_csv",
    ],
    allowedFeatureFlags: [
      "settings_access",
      "inbox",
      "orders",
      "orders_move_status",
      "appointments",
      "requests",
      "quotes",
      "invoices",
      "reports",
      "reports_done",
      "reports_feedback",
      "reports_tax",
      "broadcasts",
      "broadcasts_create",
      "broadcasts_preview",
      "broadcasts_send",
      "reviews",
      "reviews_list",
      "reviews_metrics",
      "reviews_optouts",
      "notifications_templates",
      "bot_simulator",
      "llm_paraphrase",
      "voice_assistant",
      "drivers",
      "delivery",
      "menu_manage",
      "menu_upload_csv",
      "printing_enabled",
      "printing_auto",
      "printing_on_accept",
      "printing_provider",
      "printing_paper_width",
      "printing_show_phone",
      "printing_header",
      "orders_auto_archive_enabled",
      "orders_grace_hours",
      "orders_new_unpaid_ttl_hours",
      "orders_archive_action",
    ],
  },
  handwerk: {
    subtitle: "Konfiguration für Kommunikation, Termine und Automationen.",
    tabs: BASE_TABS,
    sectionsByTab: {
      general: [
        "general_basic",
        "general_imprint",
        "general_whatsapp",
        "general_consent",
        "general_inbox_privacy",
        "general_ai_persona",
        "general_locale",
        "general_reply_mode",
        "general_vat",
      ],
      appointments: ["appointments_config"],
      handover: ["handover_config"],
      branding: ["branding_config"],
      features: ["feature_flags"],
    },
    featureFlags: [
      "settings_access",
      "inbox",
      "orders",
      "orders_move_status",
      "appointments",
      "requests",
      "quotes",
      "invoices",
      "reports",
      "reports_done",
      "reports_feedback",
      "reports_tax",
      "notifications_templates",
      "bot_simulator",
      "llm_paraphrase",
      "voice_assistant",
    ],
    allowedFeatureFlags: [
      "settings_access",
      "inbox",
      "orders",
      "orders_move_status",
      "appointments",
      "requests",
      "quotes",
      "invoices",
      "reports",
      "reports_done",
      "reports_feedback",
      "reports_tax",
      "notifications_templates",
      "bot_simulator",
      "llm_paraphrase",
      "voice_assistant",
      "orders_auto_archive_enabled",
      "orders_grace_hours",
      "orders_new_unpaid_ttl_hours",
      "orders_archive_action",
    ],
  },
  fahrschule: {
    subtitle: "Konfiguration für Kommunikation, Termine und Automationen.",
    tabs: BASE_TABS,
    sectionsByTab: {
      general: [
        "general_basic",
        "general_imprint",
        "general_whatsapp",
        "general_consent",
        "general_inbox_privacy",
        "general_ai_persona",
        "general_locale",
        "general_reply_mode",
        "general_vat",
      ],
      appointments: ["appointments_config"],
      handover: ["handover_config"],
      branding: ["branding_config"],
      features: ["feature_flags"],
    },
    featureFlags: [
      "settings_access",
      "inbox",
      "orders",
      "orders_move_status",
      "appointments",
      "reports",
      "reports_done",
      "reports_feedback",
      "reports_tax",
      "broadcasts",
      "broadcasts_create",
      "broadcasts_preview",
      "broadcasts_send",
      "notifications_templates",
      "bot_simulator",
      "llm_paraphrase",
      "voice_assistant",
    ],
    allowedFeatureFlags: [
      "settings_access",
      "inbox",
      "orders",
      "orders_move_status",
      "appointments",
      "reports",
      "reports_done",
      "reports_feedback",
      "reports_tax",
      "broadcasts",
      "broadcasts_create",
      "broadcasts_preview",
      "broadcasts_send",
      "notifications_templates",
      "bot_simulator",
      "llm_paraphrase",
      "voice_assistant",
      "orders_auto_archive_enabled",
      "orders_grace_hours",
      "orders_new_unpaid_ttl_hours",
      "orders_archive_action",
    ],
  },
};

export const getSettingsConfig = (verticalId: VerticalId): SettingsConfig =>
  SETTINGS_CONFIG[verticalId] || SETTINGS_CONFIG.gastro;
