import type { ComponentType, ReactNode } from "react";
import {
  Bot,
  FileText,
  LayoutDashboard,
  Settings,
  UtensilsCrossed,
  CalendarDays,
  Briefcase,
  ClipboardList,
  Megaphone,
  Star,
  Truck,
  MessageCircle,
  PhoneCall,
} from "lucide-react";

import { KanbanBoard } from "@/features/kanban/board";
import { MenuImportWizard } from "@/features/menu/menu-import";
import { MenuManager } from "@/features/menu/menu-manager";
import { SettingsPage } from "@/features/settings/settings-page";
import { ReportsPage } from "@/features/reports/reports-page";
import { BroadcastsPage } from "@/features/broadcasts/broadcasts-page";
import { ReviewsPage } from "@/features/reviews/reviews-page";
import { BotSimulatorPage } from "@/features/preview/bot-simulator-page";
import { VerticalPlaceholderPage } from "@/components/vertical/vertical-placeholder-page";
import { TemplatesPage } from "@/features/notifications/templates-page";
import { AppointmentsPage } from "@/features/appointments/appointments-page";
import { DriversPage } from "@/features/drivers/drivers-page";
import { InboxPage } from "@/features/inbox/inbox-page";
import { VoiceAssistantPage } from "@/features/voice/voice-assistant-page";
import { PrinterSetupPage } from "@/features/printing/printer-setup-page";
import { FaqPage } from "@/features/faq/faq-page";
import { RequestsPage } from "@/features/requests/requests-page";

export type VerticalId = "gastro" | "fahrschule" | "handwerk";

export type NavItem = {
  label: string;
  href: string;
  icon: ComponentType<{ className?: string }>;
  featureFlag?: string;
  roles?: string[];
};

export type VerticalRoute = {
  path: string;
  element: ReactNode;
  index?: boolean;
  featureFlag?: string;
  roles?: string[];
};

export type VerticalConfig = {
  id: VerticalId;
  label: string;
  brandTitle: string;
  brandAccent?: string;
  appointmentLabel: string;
  appointmentCta: string;
  nav: NavItem[];
  routes: VerticalRoute[];
  widgets?: {
    dashboardTop?: ReactNode;
  };
};

export const resolveVerticalId = (businessType?: string | null): VerticalId => {
  switch (businessType) {
    case "DRIVING_SCHOOL":
      return "fahrschule";
    case "CRAFTSMANSHIP":
    case "SERVICES":
      return "handwerk";
    case "GASTRONOMY":
    case "RETAIL":
    default:
      return "gastro";
  }
};

export const verticalRegistry: Record<VerticalId, VerticalConfig> = {
  gastro: {
    id: "gastro",
    label: "Gastronomie",
    brandTitle: "GASTRODIRECT",
    brandAccent: "DIRECT",
    appointmentLabel: "Tischreservierung",
    appointmentCta: "Tisch reservieren",
    nav: [
      { label: "Live Orders", href: "/dashboard/orders", icon: LayoutDashboard, featureFlag: "orders" },
      { label: "Posteingang", href: "/dashboard/inbox", icon: MessageCircle, featureFlag: "inbox" },
      { label: "Fahrer", href: "/dashboard/drivers", icon: Truck, featureFlag: "drivers" },
      { label: "Reservierungen", href: "/dashboard/appointments", icon: CalendarDays, featureFlag: "appointments" },
      { label: "Speisekarte", href: "/dashboard/menu", icon: UtensilsCrossed, featureFlag: "menu_manage" },
      { label: "Wissensbasis", href: "/dashboard/faq", icon: FileText, featureFlag: "knowledge_base" },
      { label: "Telefon-Assistent", href: "/dashboard/voice", icon: PhoneCall, featureFlag: "voice_assistant" },
      { label: "Bot Simulator", href: "/dashboard/bot", icon: Bot, featureFlag: "bot_simulator" },
      { label: "Berichte", href: "/dashboard/reports", icon: FileText, featureFlag: "reports" },
      { label: "Broadcasts", href: "/dashboard/broadcasts", icon: Megaphone, featureFlag: "broadcasts" },
      { label: "Feedback", href: "/dashboard/reviews", icon: Star, featureFlag: "reviews" },
      { label: "Templates", href: "/dashboard/templates", icon: FileText, featureFlag: "notifications_templates" },
      { label: "Einstellungen", href: "/dashboard/settings", icon: Settings, featureFlag: "settings_access" },
    ],
    routes: [
      { index: true, path: "", element: <KanbanBoard />, featureFlag: "orders" },
      { path: "orders", element: <KanbanBoard />, featureFlag: "orders" },
      { path: "inbox", element: <InboxPage />, featureFlag: "inbox" },
      { path: "drivers", element: <DriversPage />, featureFlag: "drivers" },
      { path: "appointments", element: <AppointmentsPage />, featureFlag: "appointments" },
      {
        path: "menu",
        featureFlag: "menu_manage",
        element: <MenuManager />,
      },
      { path: "faq", element: <FaqPage />, featureFlag: "knowledge_base" },
      { path: "settings", element: <SettingsPage />, featureFlag: "settings_access" },
      { path: "printing", element: <PrinterSetupPage />, featureFlag: "settings_access" },
      { path: "broadcasts", element: <BroadcastsPage />, featureFlag: "broadcasts" },
      { path: "reviews", element: <ReviewsPage />, featureFlag: "reviews" },
      { path: "reports", element: <ReportsPage />, featureFlag: "reports" },
      { path: "bot", element: <BotSimulatorPage />, featureFlag: "bot_simulator" },
      { path: "voice", element: <VoiceAssistantPage />, featureFlag: "voice_assistant" },
      { path: "templates", element: <TemplatesPage />, featureFlag: "notifications_templates" },
    ],
  },
  fahrschule: {
    id: "fahrschule",
    label: "Fahrschule",
    brandTitle: "FAHRSCHULEDIRECT",
    brandAccent: "DIRECT",
    appointmentLabel: "Fahrstunde",
    appointmentCta: "Fahrstunde buchen",
    nav: [
      { label: "Termine", href: "/dashboard/orders", icon: CalendarDays, featureFlag: "orders" },
      { label: "Posteingang", href: "/dashboard/inbox", icon: MessageCircle, featureFlag: "inbox" },
      { label: "Fahrstunden", href: "/dashboard/appointments", icon: CalendarDays, featureFlag: "appointments" },
      { label: "Anfragen", href: "/dashboard/menu", icon: ClipboardList, featureFlag: "menu_manage" },
      { label: "Wissensbasis", href: "/dashboard/faq", icon: FileText, featureFlag: "knowledge_base" },
      { label: "Telefon-Assistent", href: "/dashboard/voice", icon: PhoneCall, featureFlag: "voice_assistant" },
      { label: "Kampagnen", href: "/dashboard/broadcasts", icon: Megaphone, featureFlag: "broadcasts" },
      { label: "Berichte", href: "/dashboard/reports", icon: FileText, featureFlag: "reports" },
      { label: "Templates", href: "/dashboard/templates", icon: FileText, featureFlag: "notifications_templates" },
      { label: "Einstellungen", href: "/dashboard/settings", icon: Settings, featureFlag: "settings_access" },
    ],
    routes: [
      { index: true, path: "", element: <VerticalPlaceholderPage title="Termine" />, featureFlag: "orders" },
      { path: "orders", element: <VerticalPlaceholderPage title="Termine" />, featureFlag: "orders" },
      { path: "inbox", element: <InboxPage />, featureFlag: "inbox" },
      { path: "appointments", element: <AppointmentsPage />, featureFlag: "appointments" },
      { path: "menu", element: <VerticalPlaceholderPage title="Anfragen" />, featureFlag: "menu_manage" },
      { path: "faq", element: <FaqPage />, featureFlag: "knowledge_base" },
      { path: "voice", element: <VoiceAssistantPage />, featureFlag: "voice_assistant" },
      { path: "broadcasts", element: <BroadcastsPage />, featureFlag: "broadcasts" },
      { path: "reports", element: <ReportsPage />, featureFlag: "reports" },
      { path: "settings", element: <SettingsPage />, featureFlag: "settings_access" },
      { path: "templates", element: <TemplatesPage />, featureFlag: "notifications_templates" },
    ],
  },
  handwerk: {
    id: "handwerk",
    label: "Handwerk",
    brandTitle: "HANDWERKDIRECT",
    brandAccent: "DIRECT",
    appointmentLabel: "Termin",
    appointmentCta: "Termin anfragen",
    nav: [
      { label: "Aufträge", href: "/dashboard/orders", icon: Briefcase, featureFlag: "orders" },
      { label: "Posteingang", href: "/dashboard/inbox", icon: MessageCircle, featureFlag: "inbox" },
      { label: "Termine", href: "/dashboard/appointments", icon: CalendarDays, featureFlag: "appointments" },
      { label: "Anfragen", href: "/dashboard/requests", icon: ClipboardList, featureFlag: "requests" },
      { label: "Wissensbasis", href: "/dashboard/faq", icon: FileText, featureFlag: "knowledge_base" },
      { label: "Telefon-Assistent", href: "/dashboard/voice", icon: PhoneCall, featureFlag: "voice_assistant" },
      { label: "Bot Simulator", href: "/dashboard/bot", icon: Bot, featureFlag: "bot_simulator" },
      { label: "Berichte", href: "/dashboard/reports", icon: FileText, featureFlag: "reports" },
      { label: "Templates", href: "/dashboard/templates", icon: FileText, featureFlag: "notifications_templates" },
      { label: "Einstellungen", href: "/dashboard/settings", icon: Settings, featureFlag: "settings_access" },
    ],
    routes: [
      { index: true, path: "", element: <VerticalPlaceholderPage title="Aufträge" />, featureFlag: "orders" },
      { path: "orders", element: <VerticalPlaceholderPage title="Aufträge" />, featureFlag: "orders" },
      { path: "inbox", element: <InboxPage />, featureFlag: "inbox" },
      { path: "appointments", element: <AppointmentsPage />, featureFlag: "appointments" },
      { path: "requests", element: <RequestsPage />, featureFlag: "requests" },
      { path: "faq", element: <FaqPage />, featureFlag: "knowledge_base" },
      { path: "voice", element: <VoiceAssistantPage />, featureFlag: "voice_assistant" },
      { path: "bot", element: <BotSimulatorPage />, featureFlag: "bot_simulator" },
      { path: "reports", element: <ReportsPage />, featureFlag: "reports" },
      { path: "settings", element: <SettingsPage />, featureFlag: "settings_access" },
      { path: "templates", element: <TemplatesPage />, featureFlag: "notifications_templates" },
    ],
  },
};
