import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { useAuth } from "@/hooks/use-auth";
import { ensureFirebaseAuth } from "@/lib/firebase";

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
    owner_summary_mode?: "TEXT" | "VOICE";
    owner_summary_emergency_only?: boolean;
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
  feature_flags?: Record<string, any>;
  menu_source?: {
    current?: {
      type?: string;
      source_url?: string;
      stored_url?: string;
      filename?: string;
      content_type?: string;
      updated_at?: string;
    };
    history?: Array<{
      type?: string;
      source_url?: string;
      stored_url?: string;
      filename?: string;
      content_type?: string;
      updated_at?: string;
    }>;
  };
  ui_theme?: {
    primary_color?: string;
    accent_color?: string;
    font_family?: string;
  };
  entitlements?: {
    voice_assistant?: {
      status?: "inactive" | "trial" | "active";
      trial_ends_at?: string;
    };
  };
  data_region?: string | null;
  message_storage_mode?: "redacted" | "metadata_only" | "full";
  message_retention_days?: number;
  consent_policy_url?: string | null;
  consent_policy_version?: string | null;
  consent_require_whatsapp?: boolean;
  consent_require_llm_text?: boolean;
  consent_require_llm_voice?: boolean;
  consent_require_llm_vision?: boolean;
  consent_admin_accepted_at?: string | null;
};

export const useTenantSettings = () => {
  const { user, isLoading } = useAuth();
  const auth = ensureFirebaseAuth();
  const hasAuthUser = Boolean(auth?.currentUser);
  return useQuery({
    queryKey: ["settings", user?.tenantId || "unknown"],
    queryFn: async () => (await api.get("/api/menu/settings")).data as TenantSettings,
    enabled: Boolean(user?.tenantId) && !isLoading && hasAuthUser,
  });
};
