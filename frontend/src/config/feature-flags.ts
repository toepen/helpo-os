import type { VerticalId } from "@/config/verticals";

export type FeatureFlagId =
  | "appointments"
  | "bot_simulator"
  | "broadcasts"
  | "broadcasts_create"
  | "broadcasts_preview"
  | "broadcasts_send"
  | "delivery"
  | "drivers"
  | "inbox"
  | "invoices"
  | "llm_paraphrase"
  | "menu_manage"
  | "menu_upload_csv"
  | "notifications_templates"
  | "orders"
  | "orders_move_status"
  | "quotes"
  | "reports"
  | "reports_done"
  | "reports_feedback"
  | "reports_tax"
  | "requests"
  | "reviews"
  | "reviews_list"
  | "reviews_metrics"
  | "reviews_optouts"
  | "settings_access"
  | "voice_assistant";

export type FeatureFlagCategory =
  | "core"
  | "orders"
  | "requests"
  | "reports"
  | "broadcasts"
  | "reviews"
  | "templates"
  | "automation"
  | "delivery"
  | "menu"
  | "voice";

export type FeatureFlagMeta = {
  id: FeatureFlagId;
  label: string;
  description: string;
  category: FeatureFlagCategory;
  verticals: VerticalId[];
};

export const FEATURE_FLAGS: FeatureFlagMeta[] = [
  {
    id: "settings_access",
    label: "Einstellungen",
    description: "Admin-Konfiguration & Regeln.",
    category: "core",
    verticals: ["gastro", "handwerk", "fahrschule"],
  },
  {
    id: "inbox",
    label: "Posteingang",
    description: "Chat-Übersicht & Human Handover.",
    category: "core",
    verticals: ["gastro", "handwerk", "fahrschule"],
  },
  {
    id: "orders",
    label: "Live Orders",
    description: "Kanban & Bestellübersicht.",
    category: "orders",
    verticals: ["gastro", "handwerk", "fahrschule"],
  },
  {
    id: "orders_move_status",
    label: "Orders: Status ändern",
    description: "Drag & Quick-Advance aktivieren.",
    category: "orders",
    verticals: ["gastro", "handwerk", "fahrschule"],
  },
  {
    id: "appointments",
    label: "Termine",
    description: "Reservierungen / Buchungsanfragen.",
    category: "core",
    verticals: ["gastro", "handwerk", "fahrschule"],
  },
  {
    id: "requests",
    label: "Anfragen",
    description: "Triage-Pipeline für Handwerk.",
    category: "requests",
    verticals: ["handwerk"],
  },
  {
    id: "quotes",
    label: "Angebote",
    description: "Quote-Workflow aktivieren.",
    category: "requests",
    verticals: ["handwerk"],
  },
  {
    id: "invoices",
    label: "Rechnungen",
    description: "Invoice-Workflow aktivieren.",
    category: "requests",
    verticals: ["handwerk"],
  },
  {
    id: "reports",
    label: "Berichte",
    description: "Zeigt Auswertungen und Steuerberichte.",
    category: "reports",
    verticals: ["gastro", "handwerk", "fahrschule"],
  },
  {
    id: "reports_done",
    label: "Reports: Abgeschlossen",
    description: "Liste der erledigten Bestellungen.",
    category: "reports",
    verticals: ["gastro", "handwerk", "fahrschule"],
  },
  {
    id: "reports_feedback",
    label: "Reports: Feedback",
    description: "Bewertungen & Opt-out.",
    category: "reports",
    verticals: ["gastro", "handwerk", "fahrschule"],
  },
  {
    id: "reports_tax",
    label: "Reports: Steuerbericht",
    description: "MwSt.-Auswertung und Export.",
    category: "reports",
    verticals: ["gastro", "handwerk", "fahrschule"],
  },
  {
    id: "broadcasts",
    label: "Broadcasts",
    description: "Kampagnen und WhatsApp-Massenversand.",
    category: "broadcasts",
    verticals: ["gastro", "fahrschule"],
  },
  {
    id: "broadcasts_create",
    label: "Broadcasts: Erstellen",
    description: "Neue Kampagnen anlegen.",
    category: "broadcasts",
    verticals: ["gastro", "fahrschule"],
  },
  {
    id: "broadcasts_preview",
    label: "Broadcasts: Vorschau",
    description: "Kosten & Empfänger anzeigen.",
    category: "broadcasts",
    verticals: ["gastro", "fahrschule"],
  },
  {
    id: "broadcasts_send",
    label: "Broadcasts: Versand",
    description: "Kampagnen live senden.",
    category: "broadcasts",
    verticals: ["gastro", "fahrschule"],
  },
  {
    id: "reviews",
    label: "Feedback",
    description: "Bewertungen und Review-Ansicht.",
    category: "reviews",
    verticals: ["gastro"],
  },
  {
    id: "reviews_list",
    label: "Reviews: Übersicht",
    description: "Bewertungen & Filterliste.",
    category: "reviews",
    verticals: ["gastro"],
  },
  {
    id: "reviews_metrics",
    label: "Reviews: Metriken",
    description: "Sterne, Durchschnitt, Trends.",
    category: "reviews",
    verticals: ["gastro"],
  },
  {
    id: "reviews_optouts",
    label: "Reviews: Opt-Outs",
    description: "Marketing-Abmeldungen anzeigen.",
    category: "reviews",
    verticals: ["gastro"],
  },
  {
    id: "notifications_templates",
    label: "Templates",
    description: "WhatsApp Vorlagen verwalten.",
    category: "templates",
    verticals: ["gastro", "handwerk", "fahrschule"],
  },
  {
    id: "bot_simulator",
    label: "Bot Simulator",
    description: "Interner Test-Chat für Teams.",
    category: "automation",
    verticals: ["gastro", "handwerk", "fahrschule"],
  },
  {
    id: "llm_paraphrase",
    label: "AI: Paraphrase",
    description: "Natürliche Status-Updates im Chat.",
    category: "automation",
    verticals: ["gastro", "handwerk", "fahrschule"],
  },
  {
    id: "voice_assistant",
    label: "Telefon-Assistent",
    description: "Voice AI im Dashboard steuern.",
    category: "voice",
    verticals: ["gastro", "handwerk", "fahrschule"],
  },
  {
    id: "drivers",
    label: "Fahrer",
    description: "Fahrer-Login & Dispatch.",
    category: "delivery",
    verticals: ["gastro"],
  },
  {
    id: "delivery",
    label: "Lieferung",
    description: "Uber/Wolt Integration aktivieren.",
    category: "delivery",
    verticals: ["gastro"],
  },
  {
    id: "menu_manage",
    label: "Speisekarte",
    description: "Menüverwaltung & Import.",
    category: "menu",
    verticals: ["gastro"],
  },
  {
    id: "menu_upload_csv",
    label: "Menu: Import/Upload",
    description: "Bild/PDF Import freischalten.",
    category: "menu",
    verticals: ["gastro"],
  },
];

export const getFeatureFlagsForVertical = (verticalId: VerticalId) =>
  FEATURE_FLAGS.filter((flag) => flag.verticals.includes(verticalId));
