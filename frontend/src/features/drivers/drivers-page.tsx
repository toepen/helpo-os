import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { PageToolbar } from "@/components/layout/page-toolbar";

type Driver = {
  id: string;
  name: string;
  phone?: string | null;
  pin_code: string;
  cash_in_hand: number;
  is_active: boolean;
};

export const DriversPage = () => {
  const queryClient = useQueryClient();
  const [form, setForm] = useState({ name: "", phone: "", pin_code: "" });

  const { data: drivers } = useQuery({
    queryKey: ["drivers"],
    queryFn: async () => (await api.get("/api/drivers")).data as Driver[],
  });

  const createMutation = useMutation({
    mutationFn: async () => {
      await api.post("/api/drivers", form);
    },
    onSuccess: () => {
      setForm({ name: "", phone: "", pin_code: "" });
      queryClient.invalidateQueries({ queryKey: ["drivers"] });
    },
  });

  const updateMutation = useMutation({
    mutationFn: async ({ id, payload }: { id: string; payload: Partial<Driver> }) => {
      await api.patch(`/api/drivers/${id}`, payload);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["drivers"] }),
  });

  const settleMutation = useMutation({
    mutationFn: async (id: string) => {
      await api.post(`/api/drivers/${id}/settle`);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["drivers"] }),
  });

  return (
    <div className="space-y-6">
      <PageToolbar
        title="Fahrer"
        subtitle="Fahrerprofile verwalten und Kasse prüfen."
        actions={
          <Button asChild variant="secondary" size="sm">
            <a href="/driver/download" target="_blank" rel="noreferrer">
              Fahrer-App Download
            </a>
          </Button>
        }
      />

      <Card>
        <CardHeader>
          <CardTitle>Fahrer Übersicht</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-3 md:grid-cols-3">
            <Input
              placeholder="Name"
              value={form.name}
              onChange={(e) => setForm((p) => ({ ...p, name: e.target.value }))}
            />
            <Input
              placeholder="Telefon (optional)"
              value={form.phone}
              onChange={(e) => setForm((p) => ({ ...p, phone: e.target.value }))}
            />
            <Input
              placeholder="PIN"
              value={form.pin_code}
              onChange={(e) => setForm((p) => ({ ...p, pin_code: e.target.value }))}
            />
            <div className="md:col-span-3">
              <Button
                size="sm"
                variant="primary"
                onClick={() => createMutation.mutate()}
                disabled={!form.name.trim() || !form.pin_code.trim()}
              >
                Fahrer speichern
              </Button>
            </div>
          </div>

          {!drivers?.length ? (
            <p className="text-sm text-slate-500">Noch keine Fahrer angelegt.</p>
          ) : null}
          {drivers?.map((driver) => (
            <div
              key={driver.id}
              className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-white shadow-sm p-3 border border-slate-100"
            >
              <div>
                <p className="font-medium text-slate-800">{driver.name}</p>
                <p className="text-xs text-slate-500">PIN: {driver.pin_code}</p>
                {driver.phone ? <p className="text-xs text-slate-500">Telefon: {driver.phone}</p> : null}
              </div>
              <div className="text-sm text-slate-600">
                Cash: € {(driver.cash_in_hand / 100).toFixed(2).replace(".", ",")}
              </div>
              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() =>
                    updateMutation.mutate({
                      id: driver.id,
                      payload: { is_active: !driver.is_active },
                    })
                  }
                >
                  {driver.is_active ? "Deaktivieren" : "Aktivieren"}
                </Button>
                <Button size="sm" variant="secondary" onClick={() => settleMutation.mutate(driver.id)}>
                  Kasse ausgleichen
                </Button>
              </div>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
};
