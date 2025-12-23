import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, CheckCircle2, Clock, Eye, Hourglass, XCircle } from "lucide-react";

import { Card } from "@/components/ui/card";
import { PageToolbar } from "@/components/layout/page-toolbar";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent } from "@/components/ui/sheet";
import { useVertical } from "@/hooks/use-vertical";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";

type Appointment = {
  id: string;
  customer_name?: string | null;
  customer_phone?: string | null;
  party_size?: number | null;
  start_time?: string | null;
  duration_minutes?: number | null;
  status: string;
  notes?: string | null;
  source?: string | null;
  created_at?: string | null;
};

const STATUS_TABS = [
  { key: "PENDING", label: "Anfragen" },
  { key: "CONFIRMED", label: "Bestätigt" },
  { key: "DECLINED", label: "Abgelehnt" },
];

const formatDate = (iso?: string | null) => {
  if (!iso) return "unbekannt";
  const ts = new Date(iso);
  if (Number.isNaN(ts.getTime())) return "unbekannt";
  return ts.toLocaleString("de-DE", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
};

export const AppointmentsPage = () => {
  const { vertical } = useVertical();
  const [status, setStatus] = useState("PENDING");
  const [selected, setSelected] = useState<Appointment | null>(null);
  const [toast, setToast] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const queryClient = useQueryClient();

  const { data, isLoading } = useQuery({
    queryKey: ["appointments", status],
    queryFn: async () => (await api.get(`/api/appointments?status=${status}`)).data as Appointment[],
    refetchInterval: 5000,
  });

  const mutation = useMutation({
    mutationFn: async ({ id, next }: { id: string; next: string }) => {
      await api.patch(`/api/appointments/${id}`, { status: next });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["appointments"] });
      queryClient.invalidateQueries({ queryKey: ["appointments", status] });
      setToast({ type: "success", text: "Termin aktualisiert." });
      setSelected(null);
    },
    onError: () => {
      setToast({ type: "error", text: "Aktualisierung fehlgeschlagen." });
    },
  });

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 2500);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const label = useMemo(() => vertical.appointmentLabel, [vertical]);

  return (
    <div className="space-y-4">
      {toast ? (
        <div
          className={cn(
            "fixed bottom-6 right-6 z-50 rounded-xl px-4 py-3 text-sm shadow-lg",
            toast.type === "success" ? "bg-emerald-600 text-white" : "bg-rose-600 text-white",
          )}
        >
          {toast.text}
        </div>
      ) : null}
      <PageToolbar
        title={label}
        subtitle="Verwalte Anfragen, bestätige oder lehne sie ab."
        filters={STATUS_TABS.map((tab) => (
          <Button
            key={tab.key}
            variant={status === tab.key ? "primary" : "secondary"}
            onClick={() => setStatus(tab.key)}
            size="sm"
          >
            {tab.key === "PENDING" ? <Hourglass className="h-4 w-4 mr-2" /> : null}
            {tab.key === "CONFIRMED" ? <Clock className="h-4 w-4 mr-2" /> : null}
            {tab.key === "DECLINED" ? <XCircle className="h-4 w-4 mr-2" /> : null}
            {tab.label}
          </Button>
        ))}
      />

      {isLoading ? (
        <p className="text-sm text-slate-500">Lade {label.toLowerCase()}…</p>
      ) : null}

      {!isLoading && (!data || data.length === 0) ? (
        <div className="rounded-2xl bg-white shadow-sm p-4 text-sm text-slate-500">Keine Einträge gefunden.</div>
      ) : null}

      <div className="grid gap-3">
        {(data || []).map((appt) => (
          <Card key={appt.id} className="p-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="text-sm font-semibold text-slate-900">
                  {appt.customer_name || "Unbekannter Gast"}
                </p>
                <p className="text-xs text-slate-500">
                  {appt.customer_phone || "Telefon fehlt"}
                </p>
              </div>
              <div className="flex items-center gap-2 text-xs text-slate-600">
                <CalendarClock className="w-4 h-4 text-slate-500" />
                <span>{formatDate(appt.start_time)}</span>
                {appt.duration_minutes ? <span>· {appt.duration_minutes} Min.</span> : null}
              </div>
            </div>

            <div className="mt-3 flex flex-wrap gap-2 text-xs text-slate-600">
              {appt.party_size ? (
                <span className="rounded-full bg-slate-100 px-2 py-1">
                  Personen: {appt.party_size}
                </span>
              ) : null}
              {appt.source ? (
                <span className="rounded-full bg-slate-100 px-2 py-1">
                  Quelle: {appt.source}
                </span>
              ) : null}
              <span
                className={cn(
                  "rounded-full px-2 py-1",
                  appt.status === "PENDING" && "bg-slate-100 text-slate-600",
                  appt.status === "CONFIRMED" &&
                    "bg-[color:var(--accent-50)] text-[color:var(--accent-600)]",
                  appt.status === "DECLINED" && "bg-slate-100 text-slate-500",
                )}
              >
                {appt.status}
              </span>
            </div>

            {appt.notes ? (
              <p className="mt-3 text-xs text-slate-600 whitespace-pre-wrap">{appt.notes}</p>
            ) : null}

            {appt.status === "PENDING" ? (
              <div className="mt-3 flex flex-wrap gap-2">
                <Button
                  size="sm"
                  className="gap-2"
                  onClick={() => mutation.mutate({ id: appt.id, next: "CONFIRMED" })}
                >
                  <CheckCircle2 className="w-4 h-4" />
                  Bestätigen
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  className="gap-2"
                  onClick={() => mutation.mutate({ id: appt.id, next: "DECLINED" })}
                >
                  <XCircle className="w-4 h-4" />
                  Ablehnen
                </Button>
              </div>
            ) : (
              <div className="mt-3 flex flex-wrap gap-2">
                <Button size="sm" variant="outline" className="gap-2" onClick={() => setSelected(appt)}>
                  <Eye className="w-4 h-4" />
                  Details
                </Button>
              </div>
            )}
          </Card>
        ))}
      </div>

      <Sheet open={Boolean(selected)} onOpenChange={(open) => (!open ? setSelected(null) : null)}>
        <SheetContent>
          <div className="px-5 py-4">
            <p className="text-lg font-semibold text-slate-900">{label} Details</p>
          </div>
          {selected ? (
            <div className="p-5 space-y-4 text-sm text-slate-700">
              <div>
                <p className="text-xs text-slate-500">Name</p>
                <p className="font-semibold">{selected.customer_name || "Unbekannt"}</p>
              </div>
              <div>
                <p className="text-xs text-slate-500">Telefon</p>
                <p>{selected.customer_phone || "—"}</p>
              </div>
              <div>
                <p className="text-xs text-slate-500">Zeit</p>
                <p>{formatDate(selected.start_time)}</p>
              </div>
              <div className="flex gap-3 flex-wrap">
                {selected.party_size ? <span>Personen: {selected.party_size}</span> : null}
                {selected.duration_minutes ? <span>Dauer: {selected.duration_minutes} Min.</span> : null}
                {selected.source ? <span>Quelle: {selected.source}</span> : null}
              </div>
              {selected.notes ? (
                <div>
                  <p className="text-xs text-slate-500">Notiz</p>
                  <p className="whitespace-pre-wrap">{selected.notes}</p>
                </div>
              ) : null}
              {selected.status === "CONFIRMED" ? (
                <Button
                  variant="outline"
                  onClick={() => mutation.mutate({ id: selected.id, next: "CANCELLED" })}
                >
                  Stornieren
                </Button>
              ) : null}
            </div>
          ) : null}
        </SheetContent>
      </Sheet>
    </div>
  );
};
