import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { Button } from "@/components/ui/button";
import { PageToolbar } from "@/components/layout/page-toolbar";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { useTenantSettings } from "@/hooks/use-tenant-settings";
import { Lock, Pencil, Trash2 } from "lucide-react";

type TemplateRow = {
  id: number;
  name: string;
  locale: string;
  event_type: string;
  header_text?: string | null;
  body_text?: string | null;
  footer_text?: string | null;
  header_vars?: string[];
  body_vars?: string[];
  footer_vars?: string[];
  is_active: boolean;
};

const TEMPLATE_VARIABLES = [
  "order_code",
  "items",
  "total",
  "eta",
  "address",
  "time",
  "status_title",
  "status_body",
];

const EVENT_TYPE_PRESETS = [
  "ORDER_CREATED",
  "COOKING",
  "READY",
  "DELIVERED",
  "CANCELLED",
];

export const TemplatesPage = () => {
  const qc = useQueryClient();
  const { data: settings } = useTenantSettings();
  const [name, setName] = useState("");
  const [eventType, setEventType] = useState("ORDER_CREATED");
  const [locale, setLocale] = useState("de");
  const [headerText, setHeaderText] = useState("");
  const [bodyText, setBodyText] = useState("");
  const [footerText, setFooterText] = useState("");
  const [editing, setEditing] = useState<TemplateRow | null>(null);
  const [previewData, setPreviewData] = useState({
    order_code: "AB1234",
    items: "2x Tonkatsu Ramen, 1x Gyoza",
    total: "23.80€",
    eta: "35 Min.",
    address: "Musterstr. 12, Berlin",
    time: "Heute, 19:30",
    status_title: "Bestellung erhalten",
    status_body: "Wir haben deine Bestellung erhalten und legen gleich los.",
  });
  const [showPreviewData, setShowPreviewData] = useState(false);
  const [showEditPreviewData, setShowEditPreviewData] = useState(true);
  const [interestSent, setInterestSent] = useState(false);

  const isEnabled = settings?.feature_flags?.notifications_templates ?? true;
  const templatesLocked = true;

  const { data, isLoading } = useQuery({
    queryKey: ["templates"],
    enabled: isEnabled && !templatesLocked,
    queryFn: async () => (await api.get("/api/notifications/templates")).data as TemplateRow[],
  });

  const createMutation = useMutation({
    mutationFn: async () => {
      await api.post("/api/notifications/templates", {
        name,
        locale,
        event_type: eventType,
        header_text: headerText || null,
        body_text: bodyText || null,
        footer_text: footerText || null,
        header_vars: [],
        body_vars: [],
        footer_vars: [],
        is_active: true,
      });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["templates"] });
      setName("");
      setHeaderText("");
      setBodyText("");
      setFooterText("");
    },
  });

  const updateMutation = useMutation({
    mutationFn: async (row: TemplateRow) => {
      await api.patch(`/api/notifications/templates/${row.id}`, {
        name: row.name,
        locale: row.locale,
        event_type: row.event_type,
        header_text: row.header_text || null,
        body_text: row.body_text || null,
        footer_text: row.footer_text || null,
        header_vars: row.header_vars || [],
        body_vars: row.body_vars || [],
        footer_vars: row.footer_vars || [],
        is_active: row.is_active,
      });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["templates"] });
      setEditing(null);
    },
  });

  const deleteMutation = useMutation({
    mutationFn: async (id: number) => {
      await api.delete(`/api/notifications/templates/${id}`);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["templates"] });
    },
  });

  const buildPreviewText = (row?: TemplateRow | null) => {
    const header = (row?.header_text || headerText || "").trim();
    const body = (row?.body_text || bodyText || "").trim();
    const footer = (row?.footer_text || footerText || "").trim();
    const render = (text: string) =>
      TEMPLATE_VARIABLES.reduce(
        (acc, key) => acc.replaceAll(`{${key}}`, (previewData as any)[key] || ""),
        text,
      );
    const parts = [];
    if (header) parts.push(`*${render(header)}*`);
    if (body) parts.push(render(body));
    if (footer) parts.push(render(footer));
    return parts.join("\n\n");
  };

  const insertVar = (value: string, setter: (v: string) => void, current: string) => {
    setter(`${current}{${value}}`);
  };

  const resetPreviewData = () => {
    setPreviewData({
      order_code: "AB1234",
      items: "2x Tonkatsu Ramen, 1x Gyoza",
      total: "23.80€",
      eta: "35 Min.",
      address: "Musterstr. 12, Berlin",
      time: "Heute, 19:30",
      status_title: "Bestellung erhalten",
      status_body: "Wir haben deine Bestellung erhalten und legen gleich los.",
    });
  };

  if (templatesLocked) {
    return (
      <div className="rounded-2xl bg-white shadow-sm px-6 py-6 text-sm text-slate-600">
        <div className="flex items-center gap-3">
          <span className="inline-flex h-10 w-10 items-center justify-center rounded-full border border-slate-200 text-slate-400">
            <Lock className="h-5 w-5" />
          </span>
          <div>
            <p className="text-base font-semibold text-slate-900">Templates kommen bald</p>
            <p className="text-sm text-slate-500">
              Wir liefern bald ein fertiges Template-System. Bis dahin werden Standard‑Vorlagen automatisch genutzt.
            </p>
          </div>
        </div>
        <div className="mt-4 flex items-center gap-3">
          <Button size="sm" onClick={() => setInterestSent(true)} disabled={interestSent}>
            {interestSent ? "Interesse notiert" : "Interesse anmelden"}
          </Button>
          {interestSent ? <span className="text-xs text-slate-500">Danke, wir melden uns.</span> : null}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageToolbar title="Templates" subtitle="Vorlagen für WhatsApp und Systemnachrichten." />
      <div>
        <h1 className="text-2xl font-black text-slate-900">WhatsApp Templates</h1>
        <p className="text-sm text-slate-500">Verwalte Status- und Systemvorlagen.</p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Neue Vorlage</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="grid gap-3 md:grid-cols-3">
            <Input placeholder="Interner Name" value={name} onChange={(e) => setName(e.target.value)} />
            <select
              className="border rounded px-3 py-2 text-sm text-slate-700"
              value={eventType}
              onChange={(e) => setEventType(e.target.value)}
            >
              {EVENT_TYPE_PRESETS.map((opt) => (
                <option key={opt} value={opt}>
                  {opt}
                </option>
              ))}
            </select>
            <Input placeholder="Locale (z.B. de)" value={locale} onChange={(e) => setLocale(e.target.value)} />
          </div>
          <div className="space-y-2">
            <div className="text-xs uppercase tracking-wide text-slate-400">Variablen</div>
            <div className="flex flex-wrap gap-2">
              {TEMPLATE_VARIABLES.map((variable) => (
                <button
                  key={variable}
                  type="button"
                  className="text-xs rounded-full border border-slate-200 px-2 py-1 text-slate-600 hover:text-slate-900"
                  onClick={() => insertVar(variable, setBodyText, bodyText)}
                >
                  {`{${variable}}`}
                </button>
              ))}
            </div>
          </div>
          <div className="space-y-2">
            <div className="flex flex-wrap gap-2">
              {TEMPLATE_VARIABLES.map((variable) => (
                <button
                  key={`header-${variable}`}
                  type="button"
                  className="text-xs rounded-full border border-slate-200 px-2 py-1 text-slate-600 hover:text-slate-900"
                  onClick={() => insertVar(variable, setHeaderText, headerText)}
                >
                  Header {`{${variable}}`}
                </button>
              ))}
            </div>
            <Input placeholder="Header (optional)" value={headerText} onChange={(e) => setHeaderText(e.target.value)} />
          </div>
          <div className="space-y-2">
            <div className="flex flex-wrap gap-2">
              {TEMPLATE_VARIABLES.map((variable) => (
                <button
                  key={`body-${variable}`}
                  type="button"
                  className="text-xs rounded-full border border-slate-200 px-2 py-1 text-slate-600 hover:text-slate-900"
                  onClick={() => insertVar(variable, setBodyText, bodyText)}
                >
                  Body {`{${variable}}`}
                </button>
              ))}
            </div>
            <Textarea placeholder="Body (Pflicht)" value={bodyText} onChange={(e) => setBodyText(e.target.value)} />
          </div>
          <div className="space-y-2">
            <div className="flex flex-wrap gap-2">
              {TEMPLATE_VARIABLES.map((variable) => (
                <button
                  key={`footer-${variable}`}
                  type="button"
                  className="text-xs rounded-full border border-slate-200 px-2 py-1 text-slate-600 hover:text-slate-900"
                  onClick={() => insertVar(variable, setFooterText, footerText)}
                >
                  Footer {`{${variable}}`}
                </button>
              ))}
            </div>
            <Textarea placeholder="Footer (optional)" value={footerText} onChange={(e) => setFooterText(e.target.value)} />
          </div>
          <div className="rounded-xl bg-slate-50 shadow-sm p-3 text-sm text-slate-700">
            <p className="text-xs uppercase tracking-wide text-slate-400">Vorschau</p>
            <p className="mt-2 whitespace-pre-line">{buildPreviewText(null)}</p>
          </div>
          <details
            className="rounded-xl bg-white shadow-sm p-3"
            open={showPreviewData}
            onToggle={(e) => setShowPreviewData((e.currentTarget as HTMLDetailsElement).open)}
          >
            <summary className="cursor-pointer text-xs uppercase tracking-wide text-slate-400">
              Preview-Daten
            </summary>
            <div className="grid gap-2 md:grid-cols-2 mt-3">
              <Input
                placeholder="Bestellcode"
                value={previewData.order_code}
                onChange={(e) => setPreviewData({ ...previewData, order_code: e.target.value })}
              />
              <Input
                placeholder="ETA"
                value={previewData.eta}
                onChange={(e) => setPreviewData({ ...previewData, eta: e.target.value })}
              />
              <Input
                placeholder="Total"
                value={previewData.total}
                onChange={(e) => setPreviewData({ ...previewData, total: e.target.value })}
              />
              <Input
                placeholder="Zeit"
                value={previewData.time}
                onChange={(e) => setPreviewData({ ...previewData, time: e.target.value })}
              />
              <Input
                placeholder="Adresse"
                value={previewData.address}
                onChange={(e) => setPreviewData({ ...previewData, address: e.target.value })}
              />
              <Input
                placeholder="Status Titel"
                value={previewData.status_title}
                onChange={(e) => setPreviewData({ ...previewData, status_title: e.target.value })}
              />
              <Input
                placeholder="Status Text"
                value={previewData.status_body}
                onChange={(e) => setPreviewData({ ...previewData, status_body: e.target.value })}
              />
              <Input
                placeholder="Artikel"
                value={previewData.items}
                onChange={(e) => setPreviewData({ ...previewData, items: e.target.value })}
              />
            </div>
          </details>
          <Button variant="ghost" size="sm" type="button" onClick={resetPreviewData}>
            Vorschau zurücksetzen
          </Button>
          <Button
            onClick={() => createMutation.mutate()}
            disabled={createMutation.isPending || !name || !bodyText}
          >
            {createMutation.isPending ? "Speichere..." : "Vorlage anlegen"}
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Vorhandene Vorlagen</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          {isLoading ? (
            <p className="text-sm text-slate-500">Lade...</p>
          ) : data?.length ? (
            data.map((row) => (
              <div key={row.id} className="rounded-lg border border-slate-200 p-3">
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <p className="text-sm font-semibold">{row.name}</p>
                    <p className="text-xs text-slate-500">
                      {row.event_type} · {row.locale}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs text-slate-500">{row.is_active ? "aktiv" : "inaktiv"}</span>
                    <button
                      type="button"
                      className="rounded-full border border-slate-200 p-1 text-slate-500 hover:text-slate-900"
                      onClick={() => setEditing(row)}
                      aria-label="Vorlage bearbeiten"
                    >
                      <Pencil className="h-4 w-4" />
                    </button>
                    <button
                      type="button"
                      className="rounded-full border border-rose-200 p-1 text-rose-500 hover:text-rose-700"
                      onClick={() => deleteMutation.mutate(row.id)}
                      aria-label="Vorlage löschen"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </div>
                {row.header_text ? <p className="text-xs text-slate-600 mt-2">Header: {row.header_text}</p> : null}
                {row.body_text ? <p className="text-xs text-slate-600 mt-1">Body: {row.body_text}</p> : null}
                {row.footer_text ? <p className="text-xs text-slate-600 mt-1">Footer: {row.footer_text}</p> : null}
              </div>
            ))
          ) : (
            <p className="text-sm text-slate-500">Keine Vorlagen angelegt.</p>
          )}
        </CardContent>
      </Card>

      {editing ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 px-4">
          <div className="w-full max-w-xl rounded-2xl bg-white p-6 shadow-xl space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-semibold">Vorlage bearbeiten</h3>
              <button className="text-slate-500" onClick={() => setEditing(null)}>
                ✕
              </button>
            </div>
            <div className="grid gap-3 md:grid-cols-2">
              <Input value={editing.name} onChange={(e) => setEditing({ ...editing, name: e.target.value })} />
              <Input value={editing.locale} onChange={(e) => setEditing({ ...editing, locale: e.target.value })} />
            </div>
            <select
              className="border rounded px-3 py-2 text-sm text-slate-700"
              value={editing.event_type}
              onChange={(e) => setEditing({ ...editing, event_type: e.target.value })}
            >
              {EVENT_TYPE_PRESETS.map((opt) => (
                <option key={opt} value={opt}>
                  {opt}
                </option>
              ))}
            </select>
            <div className="space-y-2">
              <div className="text-xs uppercase tracking-wide text-slate-400">Variablen</div>
              <div className="flex flex-wrap gap-2">
                {TEMPLATE_VARIABLES.map((variable) => (
                  <button
                    key={variable}
                    type="button"
                    className="text-xs rounded-full border border-slate-200 px-2 py-1 text-slate-600 hover:text-slate-900"
                    onClick={() =>
                      setEditing({
                        ...editing,
                        body_text: `${editing.body_text || ""}{${variable}}`,
                      })
                    }
                  >
                    {`{${variable}}`}
                  </button>
                ))}
              </div>
            </div>
            <Input
              placeholder="Header"
              value={editing.header_text || ""}
              onChange={(e) => setEditing({ ...editing, header_text: e.target.value })}
            />
            <Textarea
              placeholder="Body"
              value={editing.body_text || ""}
              onChange={(e) => setEditing({ ...editing, body_text: e.target.value })}
            />
            <Textarea
              placeholder="Footer"
              value={editing.footer_text || ""}
              onChange={(e) => setEditing({ ...editing, footer_text: e.target.value })}
            />
            <div className="rounded-xl bg-slate-50 shadow-sm p-3 text-sm text-slate-700">
              <p className="text-xs uppercase tracking-wide text-slate-400">Vorschau</p>
              <p className="mt-2 whitespace-pre-line">{buildPreviewText(editing)}</p>
            </div>
            <details
              className="rounded-xl bg-white shadow-sm p-3"
              open={showEditPreviewData}
              onToggle={(e) => setShowEditPreviewData((e.currentTarget as HTMLDetailsElement).open)}
            >
              <summary className="cursor-pointer text-xs uppercase tracking-wide text-slate-400">
                Preview-Daten
              </summary>
              <div className="grid gap-2 md:grid-cols-2 mt-3">
                <Input
                  placeholder="Bestellcode"
                  value={previewData.order_code}
                  onChange={(e) => setPreviewData({ ...previewData, order_code: e.target.value })}
                />
                <Input
                  placeholder="ETA"
                  value={previewData.eta}
                  onChange={(e) => setPreviewData({ ...previewData, eta: e.target.value })}
                />
                <Input
                  placeholder="Total"
                  value={previewData.total}
                  onChange={(e) => setPreviewData({ ...previewData, total: e.target.value })}
                />
                <Input
                  placeholder="Zeit"
                  value={previewData.time}
                  onChange={(e) => setPreviewData({ ...previewData, time: e.target.value })}
                />
                <Input
                  placeholder="Adresse"
                  value={previewData.address}
                  onChange={(e) => setPreviewData({ ...previewData, address: e.target.value })}
                />
                <Input
                  placeholder="Status Titel"
                  value={previewData.status_title}
                  onChange={(e) => setPreviewData({ ...previewData, status_title: e.target.value })}
                />
                <Input
                  placeholder="Status Text"
                  value={previewData.status_body}
                  onChange={(e) => setPreviewData({ ...previewData, status_body: e.target.value })}
                />
                <Input
                  placeholder="Artikel"
                  value={previewData.items}
                  onChange={(e) => setPreviewData({ ...previewData, items: e.target.value })}
                />
              </div>
            </details>
            <div className="flex items-center gap-2">
              <label className="text-sm text-slate-600">Aktiv</label>
              <input
                type="checkbox"
                checked={editing.is_active}
                onChange={(e) => setEditing({ ...editing, is_active: e.target.checked })}
              />
            </div>
            <div className="flex justify-end gap-2">
              <Button variant="outline" onClick={() => setEditing(null)}>
                Abbrechen
              </Button>
              <Button onClick={() => editing && updateMutation.mutate(editing)} disabled={updateMutation.isPending}>
                Speichern
              </Button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
};
