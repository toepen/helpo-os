import { useEffect, useMemo, useState } from "react";
import { format } from "date-fns";
import { de } from "date-fns/locale";
import { FileText, ListChecks, MessageCircle, Receipt, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { PageToolbar } from "@/components/layout/page-toolbar";
import { api } from "@/lib/api";
import { useTenantSettings } from "@/hooks/use-tenant-settings";

type OrderRow = {
  id: string;
  status?: string;
  created_at?: string | null;
  customer_name?: string | null;
  customer_phone_id?: string | null;
  delivery_address_json?: Record<string, any> | null;
  items: { name: string; quantity: number; customization?: string | null }[];
  total_cents?: number;
  invoice_url?: string | null;
  order_type?: string | null;
  archive_reason?: string | null;
};

export const ReportsPage = () => {
  const { data: settings } = useTenantSettings();
  const [orders, setOrders] = useState<OrderRow[]>([]);
  const [selected, setSelected] = useState<OrderRow | null>(null);
  const [showInvoice, setShowInvoice] = useState(false);
  const [activeTab, setActiveTab] = useState<"DONE" | "CANCELLED" | "FEEDBACK" | "TAX">("DONE");
  const [search, setSearch] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [taxFrom, setTaxFrom] = useState("");
  const [taxTo, setTaxTo] = useState("");
  const [taxReport, setTaxReport] = useState<any | null>(null);

  useEffect(() => {
    const load = async () => {
      const res = await api.get("/api/reports/orders");
      const all = (res.data as OrderRow[]) || [];
      all.sort((a, b) => {
        const at = a.created_at ? new Date(a.created_at).getTime() : 0;
        const bt = b.created_at ? new Date(b.created_at).getTime() : 0;
        return bt - at;
      });
      setOrders(all);
    };
    load();
  }, []);

  useEffect(() => {
    const flags = settings?.feature_flags || {};
    const allowed = [
      flags.reports_done !== false ? "DONE" : null,
      flags.reports_done !== false ? "CANCELLED" : null,
      flags.reports_feedback !== false ? "FEEDBACK" : null,
      flags.reports_tax !== false ? "TAX" : null,
    ].filter(Boolean) as Array<"DONE" | "CANCELLED" | "FEEDBACK" | "TAX">;
    if (allowed.length > 0 && !allowed.includes(activeTab)) {
      setActiveTab(allowed[0]);
    }
  }, [settings, activeTab]);

  useEffect(() => {
    if (activeTab !== "TAX") return;
    const loadTax = async () => {
      const params = new URLSearchParams();
      if (taxFrom) params.set("date_from", taxFrom);
      if (taxTo) params.set("date_to", taxTo);
      const res = await api.get(`/api/reports/tax?${params.toString()}`);
      setTaxReport(res.data);
    };
    loadTax();
  }, [activeTab, taxFrom, taxTo]);

  const selectedAddress = useMemo(() => {
    if (!selected?.delivery_address_json) return null;
    return (
      selected.delivery_address_json.formatted ||
      selected.delivery_address_json.address ||
      selected.delivery_address_json.street ||
      null
    );
  }, [selected]);

  const baseFilteredOrders = useMemo(() => {
    const q = search.trim().toLowerCase();
    const fromTs = dateFrom ? new Date(dateFrom).setHours(0, 0, 0, 0) : null;
    const toTs = dateTo ? new Date(dateTo).setHours(23, 59, 59, 999) : null;
    return orders.filter((order) => {
      const createdTs = order.created_at ? new Date(order.created_at).getTime() : null;
      if (fromTs && (!createdTs || createdTs < fromTs)) return false;
      if (toTs && (!createdTs || createdTs > toTs)) return false;
      if (!q) return true;
      const addr =
        order.delivery_address_json?.formatted ||
        order.delivery_address_json?.address ||
        order.delivery_address_json?.street ||
        "";
      return (
        order.id.toLowerCase().includes(q) ||
        (order.customer_name || "").toLowerCase().includes(q) ||
        addr.toLowerCase().includes(q)
      );
    });
  }, [orders, search, dateFrom, dateTo]);

  const filteredOrders = useMemo(
    () => baseFilteredOrders.filter((o) => ["DONE", "DELIVERED"].includes(String(o.status))),
    [baseFilteredOrders],
  );

  const cancelledOrders = useMemo(
    () => baseFilteredOrders.filter((o) => String(o.status) === "CANCELLED"),
    [baseFilteredOrders],
  );
  const doneCount = filteredOrders.length;
  const cancelledCount = cancelledOrders.length;

  return (
    <div className="space-y-6">
      <PageToolbar title="Berichte" subtitle="Übersichten, Feedback und Steuerberichte." />
      <div className="grid gap-4 lg:grid-cols-[220px_1fr]">
        <div className="flex flex-col gap-2">
          {(settings?.feature_flags?.reports_done ?? true) ? (
            <Button
              variant={activeTab === "DONE" ? "primary" : "secondary"}
              className="justify-between"
              onClick={() => setActiveTab("DONE")}
            >
              <span className="inline-flex items-center gap-2">
                <ListChecks className="h-4 w-4" />
                Abgeschlossen
              </span>
              <span
                className={`ml-2 inline-flex min-w-[28px] items-center justify-center rounded-full px-2 py-0.5 text-xs font-semibold ${
                  activeTab === "DONE" ? "bg-white/20 text-white" : "bg-slate-200 text-slate-700"
                }`}
              >
                {doneCount}
              </span>
            </Button>
          ) : null}
          {(settings?.feature_flags?.reports_done ?? true) ? (
            <Button
              variant={activeTab === "CANCELLED" ? "primary" : "secondary"}
              className="justify-between"
              onClick={() => setActiveTab("CANCELLED")}
            >
              <span className="inline-flex items-center gap-2">
                <X className="h-4 w-4" />
                Storniert
              </span>
              <span
                className={`ml-2 inline-flex min-w-[28px] items-center justify-center rounded-full px-2 py-0.5 text-xs font-semibold ${
                  activeTab === "CANCELLED" ? "bg-white/20 text-white" : "bg-slate-200 text-slate-700"
                }`}
              >
                {cancelledCount}
              </span>
            </Button>
          ) : null}
          {(settings?.feature_flags?.reports_feedback ?? true) ? (
            <Button
              variant={activeTab === "FEEDBACK" ? "primary" : "secondary"}
              className="justify-start"
              onClick={() => setActiveTab("FEEDBACK")}
            >
              <span className="inline-flex items-center gap-2">
                <MessageCircle className="h-4 w-4" />
                Feedback & Opt-Out
              </span>
            </Button>
          ) : null}
          {(settings?.feature_flags?.reports_tax ?? true) ? (
            <Button
              variant={activeTab === "TAX" ? "primary" : "secondary"}
              className="justify-start"
              onClick={() => setActiveTab("TAX")}
            >
              <span className="inline-flex items-center gap-2">
                <Receipt className="h-4 w-4" />
                Steuerbericht
              </span>
            </Button>
          ) : null}
        </div>
        <Card className="p-4">
          {activeTab === "DONE" ? (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <Input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Suche nach Name, ID, Adresse"
                className="max-w-xs"
              />
              <Input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
              <Input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
              <Button
                variant="outline"
                onClick={() => {
                  setSearch("");
                  setDateFrom("");
                  setDateTo("");
                }}
              >
                Reset
              </Button>
              <span className="ml-auto text-xs text-slate-500 self-center">
                {filteredOrders.length} Einträge
              </span>
            </div>

            {filteredOrders.length === 0 ? (
              <p className="text-sm text-slate-500">Keine abgeschlossenen Bestellungen im Filter.</p>
            ) : (
              <div className="divide-y">
                {filteredOrders.map((order) => (
                  <button
                    key={order.id}
                    className="w-full text-left py-3 flex items-center justify-between gap-4 hover:bg-slate-50 rounded-lg px-2"
                    onClick={() => {
                      setSelected(order);
                      setShowInvoice(false);
                    }}
                  >
                    <div>
                      <p className="text-sm font-semibold text-slate-900">#{order.id.slice(-6)}</p>
                      <p className="text-xs text-slate-500">
                        {order.created_at
                          ? format(new Date(order.created_at), "dd.MM.yyyy • HH:mm", { locale: de })
                          : "Unbekannt"}
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="text-sm font-semibold text-slate-900">
                        {((order.total_cents || 0) / 100).toFixed(2).replace(".", ",")} €
                      </p>
                      <p className="text-xs text-slate-500">{order.customer_name || "Gast"}</p>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>
        ) : activeTab === "CANCELLED" ? (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <Input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Suche nach Name, ID, Adresse"
                className="max-w-xs"
              />
              <Input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
              <Input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
              <Button
                variant="outline"
                onClick={() => {
                  setSearch("");
                  setDateFrom("");
                  setDateTo("");
                }}
              >
                Reset
              </Button>
              <span className="ml-auto text-xs text-slate-500 self-center">
                {cancelledOrders.length} Einträge
              </span>
            </div>

            {cancelledOrders.length === 0 ? (
              <p className="text-sm text-slate-500">Keine stornierten Bestellungen im Filter.</p>
            ) : (
              <div className="divide-y">
                {cancelledOrders.map((order) => (
                  <button
                    key={order.id}
                    className="w-full text-left py-3 flex items-center justify-between gap-4 hover:bg-slate-50 rounded-lg px-2"
                    onClick={() => {
                      setSelected(order);
                      setShowInvoice(false);
                    }}
                  >
                    <div>
                      <p className="text-sm font-semibold text-slate-900">#{order.id.slice(-6)}</p>
                      <p className="text-xs text-slate-500">
                        {order.created_at
                          ? format(new Date(order.created_at), "dd.MM.yyyy • HH:mm", { locale: de })
                          : "Unbekannt"}
                      </p>
                      {order.archive_reason ? (
                        <span className="mt-1 inline-flex items-center rounded-full border border-rose-200 bg-rose-50 px-2 py-0.5 text-[10px] font-semibold text-rose-700">
                          {order.archive_reason === "AUTO_ARCHIVE"
                            ? "Auto‑Archiv"
                            : order.archive_reason === "MANUAL_CANCEL"
                              ? "Manuell"
                              : order.archive_reason}
                        </span>
                      ) : null}
                    </div>
                    <div className="text-right">
                      <p className="text-sm font-semibold text-slate-900">
                        {((order.total_cents || 0) / 100).toFixed(2).replace(".", ",")} €
                      </p>
                      <p className="text-xs text-slate-500">{order.customer_name || "Gast"}</p>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>
        ) : activeTab === "FEEDBACK" ? (
          <div className="space-y-2">
            <p className="text-sm text-slate-600">
              Kundenbewertungen und Marketing-Abmeldungen werden hier ergänzt, sobald der UX-Flow final ist.
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <Button
                variant="secondary"
                onClick={() => {
                  const today = new Date().toISOString().slice(0, 10);
                  setTaxFrom(today);
                  setTaxTo(today);
                }}
              >
                Heute
              </Button>
              <Button
                variant="secondary"
                onClick={() => {
                  const to = new Date();
                  const from = new Date();
                  from.setDate(to.getDate() - 6);
                  setTaxFrom(from.toISOString().slice(0, 10));
                  setTaxTo(to.toISOString().slice(0, 10));
                }}
              >
                Letzte 7 Tage
              </Button>
              <Button
                variant="secondary"
                onClick={() => {
                  const to = new Date();
                  const from = new Date(to.getFullYear(), to.getMonth(), 1);
                  setTaxFrom(from.toISOString().slice(0, 10));
                  setTaxTo(to.toISOString().slice(0, 10));
                }}
              >
                Dieser Monat
              </Button>
              <Input type="date" value={taxFrom} onChange={(e) => setTaxFrom(e.target.value)} />
              <Input type="date" value={taxTo} onChange={(e) => setTaxTo(e.target.value)} />
              <Button
                variant="outline"
                onClick={() => {
                  setTaxFrom("");
                  setTaxTo("");
                }}
              >
                Reset
              </Button>
            </div>

            <div className="grid gap-3 md:grid-cols-3">
              <Card className="p-4">
                <p className="text-xs text-slate-500 uppercase">Brutto</p>
                <p className="text-lg font-semibold">
                  {taxReport ? ((taxReport.summary?.gross_cents || 0) / 100).toFixed(2).replace(".", ",") : "0,00"} €
                </p>
              </Card>
              <Card className="p-4">
                <p className="text-xs text-slate-500 uppercase">Netto</p>
                <p className="text-lg font-semibold">
                  {taxReport ? ((taxReport.summary?.net_cents || 0) / 100).toFixed(2).replace(".", ",") : "0,00"} €
                </p>
              </Card>
              <Card className="p-4">
                <p className="text-xs text-slate-500 uppercase">MwSt. ({taxReport?.vat_rate_percent || 19}%)</p>
                <p className="text-lg font-semibold">
                  {taxReport ? ((taxReport.summary?.vat_cents || 0) / 100).toFixed(2).replace(".", ",") : "0,00"} €
                </p>
              </Card>
            </div>

            <div className="border rounded-lg overflow-hidden">
              <div className="grid grid-cols-4 bg-slate-50 text-xs font-semibold text-slate-500 px-3 py-2">
                <span>Datum</span>
                <span>Brutto</span>
                <span>Netto</span>
                <span>MwSt.</span>
              </div>
              {(taxReport?.daily || []).length === 0 ? (
                <div className="p-3 text-sm text-slate-500">Keine Daten im Zeitraum.</div>
              ) : (
                taxReport.daily.map((row: any) => (
                  <div key={row.date} className="grid grid-cols-4 px-3 py-2 text-sm border-t">
                    <span>{row.date}</span>
                    <span>{((row.gross_cents || 0) / 100).toFixed(2).replace(".", ",")} €</span>
                    <span>{((row.net_cents || 0) / 100).toFixed(2).replace(".", ",")} €</span>
                    <span>{((row.vat_cents || 0) / 100).toFixed(2).replace(".", ",")} €</span>
                  </div>
                ))
              )}
            </div>
          </div>
        )}
        </Card>
      </div>

      {selected ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4">
          <div className="w-full max-w-2xl rounded-2xl bg-white p-6 shadow-xl">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-slate-500">Bestellung</p>
                <h3 className="text-xl font-semibold text-slate-900">#{selected.id}</h3>
              </div>
              <Button variant="ghost" onClick={() => setSelected(null)}>
                <X className="w-4 h-4" />
              </Button>
            </div>

            <div className="mt-4 grid gap-4 md:grid-cols-2 text-sm">
              <div>
                <p className="text-xs font-semibold text-slate-500 uppercase">Kunde</p>
                <p className="text-slate-900">{selected.customer_name || "Gast"}</p>
                <p className="text-xs text-slate-500">{selected.customer_phone_id || ""}</p>
              </div>
              <div>
                <p className="text-xs font-semibold text-slate-500 uppercase">Datum</p>
                <p className="text-slate-900">
                  {selected.created_at
                    ? format(new Date(selected.created_at), "dd.MM.yyyy • HH:mm", { locale: de })
                    : "Unbekannt"}
                </p>
                <p className="text-xs text-slate-500">{selected.order_type || ""}</p>
                {selected.archive_reason ? (
                  <p className="text-xs text-slate-500">
                    Grund:{" "}
                    {selected.archive_reason === "AUTO_ARCHIVE"
                      ? "Auto‑Archiv"
                      : selected.archive_reason === "MANUAL_CANCEL"
                        ? "Manuell storniert"
                        : selected.archive_reason}
                  </p>
                ) : null}
              </div>
              <div className="md:col-span-2">
                <p className="text-xs font-semibold text-slate-500 uppercase">Adresse</p>
                <p className="text-slate-900">{selectedAddress || "Abholung"}</p>
              </div>
            </div>

            <div className="mt-4">
              <p className="text-xs font-semibold text-slate-500 uppercase mb-2">Bestellte Artikel</p>
              <div className="space-y-2">
                {selected.items.map((item, idx) => (
                  <div key={`${item.name}-${idx}`} className="flex justify-between text-sm">
                    <span>
                      {item.quantity}x {item.name}
                      {item.customization ? ` · ${item.customization}` : ""}
                    </span>
                    <span className="text-slate-500">{item.customization ? "Notiz" : ""}</span>
                  </div>
                ))}
              </div>
              <div className="mt-3 flex items-center justify-between font-semibold">
                <span>Gesamt</span>
                <span>{((selected.total_cents || 0) / 100).toFixed(2).replace(".", ",")} €</span>
              </div>
            </div>

            <div className="mt-5 flex items-center gap-2">
              {selected.invoice_url ? (
                <Button variant="outline" onClick={() => setShowInvoice((prev) => !prev)}>
                  <FileText className="w-4 h-4 mr-2" />
                  Rechnung {showInvoice ? "ausblenden" : "anzeigen"}
                </Button>
              ) : (
                <span className="text-xs text-slate-500">Keine Rechnung verfügbar.</span>
              )}
              <Button className="ml-auto" onClick={() => setSelected(null)}>
                Schließen
              </Button>
            </div>

            {showInvoice && selected.invoice_url ? (
              <div className="mt-4 border rounded-xl overflow-hidden">
                <iframe title="Rechnung" src={selected.invoice_url} className="w-full h-96" />
              </div>
            ) : null}
          </div>
        </div>
      ) : null}
    </div>
  );
};
