import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";

type SettingsForm = {
  opening_hours: string;
  payment_methods: string;
  address_imprint: string;
  ai_persona_instructions: string;
  payment_config: {
    cash_enabled: boolean;
    card_at_door_enabled: boolean;
    paypal_enabled: boolean;
    stripe_enabled: boolean;
    stripe_account_id?: string | null;
    sells_alcohol?: boolean;
  };
};

export const SettingsPage = () => {
  const queryClient = useQueryClient();
  const { register, handleSubmit, reset, watch } = useForm<SettingsForm>();

  const { data } = useQuery({
    queryKey: ["settings"],
    queryFn: async () => (await api.get("/api/menu/settings")).data as SettingsForm,
    onSuccess: (d) => reset(d),
  });

  const mutation = useMutation({
    mutationFn: async (values: SettingsForm) => {
      const formData = new FormData();
      formData.append("opening_hours", values.opening_hours || "");
      formData.append("payment_methods", values.payment_methods || "");
      formData.append("address_imprint", values.address_imprint || "");
      formData.append("ai_persona_instructions", values.ai_persona_instructions || "");
      formData.append("cash_enabled", String(values.payment_config?.cash_enabled ?? false));
      formData.append("card_at_door_enabled", String(values.payment_config?.card_at_door_enabled ?? false));
      formData.append("paypal_enabled", String(values.payment_config?.paypal_enabled ?? false));
      formData.append("stripe_enabled", String(values.payment_config?.stripe_enabled ?? false));
      formData.append("stripe_account_id", values.payment_config?.stripe_account_id || "");
      formData.append("sells_alcohol", String(values.payment_config?.sells_alcohol ?? false));
      await api.patch("/api/menu/settings", formData, { headers: { "Content-Type": "multipart/form-data" } });
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["settings"] }),
  });

  const paymentConfig = watch("payment_config");

  useEffect(() => {
    if (data) reset(data);
  }, [data, reset]);

  return (
    <div className="p-6 max-w-4xl mx-auto space-y-6">
      <h1 className="text-3xl font-black text-slate-800">Restaurant Konfiguration</h1>
      <form onSubmit={handleSubmit((vals) => mutation.mutate(vals))} className="space-y-6">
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
              <label className="block text-sm font-bold mb-1">KI Persona</label>
              <Textarea {...register("ai_persona_instructions")} placeholder="Sei höflich und effizient." />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>💳 Zahlungsmethoden</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <label className="flex items-center gap-2 text-sm font-medium">
              <input type="checkbox" {...register("payment_config.cash_enabled")} /> Barzahlung
            </label>
            <label className="flex items-center gap-2 text-sm font-medium">
              <input type="checkbox" {...register("payment_config.card_at_door_enabled")} /> Karte beim Fahrer (Terminal)
            </label>
            <label className="flex items-center gap-2 text-sm font-medium">
              <input type="checkbox" {...register("payment_config.stripe_enabled")} /> Online (Apple Pay / Klarna / PayPal via Stripe)
            </label>
            {paymentConfig?.stripe_enabled && (
              <Input {...register("payment_config.stripe_account_id")} placeholder="Stripe Connect Account ID" />
            )}
            <label className="flex items-center gap-2 text-sm font-medium">
              <input type="checkbox" {...register("payment_config.sells_alcohol")} /> Alkohol im Sortiment (zeigt Ausweis-Hinweis)
            </label>
          </CardContent>
        </Card>

        <Button type="submit" size="lg" className="w-full" disabled={mutation.isPending}>
          {mutation.isPending ? "Speichere..." : "Speichern"}
        </Button>
      </form>
    </div>
  );
};
