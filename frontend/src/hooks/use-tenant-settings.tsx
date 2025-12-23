import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";

export type TenantSettings = {
  opening_hours: string;
  payment_methods: string;
  address_imprint: string;
  ai_persona_instructions: string;
  locale?: string;
  reply_mode?: "TEXT" | "VOICE" | "BOTH";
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
    note?: string;
    agent_id?: string;
    phone_number?: string;
    voice_id?: string;
  };
  appointment_mode?: "NONE" | "LINK" | "REQUEST" | "INSTANT";
  appointment_provider_url?: string | null;
  appointment_slot_minutes?: number;
  appointment_capacity?: number;
  appointment_notify_phone?: string | null;
  appointment_grace_minutes?: number;
  handover_notify_phone?: string | null;
  handover_timeout_minutes?: number;
  delivery_provider?: "NONE" | "UBER" | "WOLT";
  delivery_api_key?: string | null;
  delivery_client_id?: string | null;
  delivery_customer_id?: string | null;
  delivery_webhook_secret?: string | null;
  driver_notify_whatsapp?: boolean;
  whatsapp_business_number?: string | null;
  minimum_order_cents?: number;
  delivery_fee_cents?: number;
  vat_rate_percent?: number;
  payment_config: {
    cash_enabled: boolean;
    card_at_door_enabled: boolean;
    paypal_enabled: boolean;
    stripe_enabled: boolean;
    payment_provider?: "CASH" | "STRIPE" | "PAYPAL";
    stripe_account_id?: string | null;
    paypal_client_id?: string | null;
    paypal_client_secret?: string | null;
    paypal_sandbox_enabled?: boolean;
    sells_alcohol?: boolean;
  };
  feature_flags?: Record<string, boolean>;
  ui_theme?: {
    primary_color?: string;
    accent_color?: string;
    font_family?: string;
  };
};

export const useTenantSettings = () => {
  return useQuery({
    queryKey: ["settings"],
    queryFn: async () => (await api.get("/api/menu/settings")).data as TenantSettings,
  });
};
