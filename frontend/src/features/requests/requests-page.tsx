import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, Clock, MapPin, Phone, User } from "lucide-react";
import { format } from "date-fns";

import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { PageToolbar } from "@/components/layout/page-toolbar";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Sheet, SheetContent } from "@/components/ui/sheet";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Checkbox } from "@/components/ui/checkbox";
import { useAuth } from "@/hooks/use-auth";

type RequestRow = {
  id: string;
  status: string;
  urgency: string;
  category?: string | null;
  object_type?: string | null;
  description?: string | null;
  customer_name?: string | null;
  customer_phone?: string | null;
  address_json?: any;
  preferred_windows?: any;
  summary_text?: string | null;
  emergency_flag?: boolean;
  created_at?: string | null;
  updated_at?: string | null;
  source?: string | null;
};

type RequestAttachment = {
  id: number;
  media_url: string;
  media_type?: string | null;
  label?: string | null;
  created_at?: string | null;
};

type RequestHistory = {
  id: number;
  from_status?: string | null;
  to_status: string;
  note?: string | null;
  created_by?: string | null;
  created_at?: string | null;
};

type RequestDetail = RequestRow & {
  attachments: RequestAttachment[];
  history: RequestHistory[];
};

const STATUS_COLUMNS = [
  { id: "NEW", label: "Neu", tone: "bg-slate-50 text-slate-700" },
  { id: "QUALIFYING", label: "Qualifizieren", tone: "bg-amber-50 text-amber-800" },
  { id: "OFFER_SENT", label: "Angebot", tone: "bg-indigo-50 text-indigo-800" },
  { id: "SCHEDULED", label: "Geplant", tone: "bg-emerald-50 text-emerald-800" },
  { id: "IN_PROGRESS", label: "In Arbeit", tone: "bg-sky-50 text-sky-800" },
  { id: "DONE", label: "Erledigt", tone: "bg-slate-100 text-slate-700" },
  { id: "DECLINED", label: "Abgelehnt", tone: "bg-rose-50 text-rose-700" },
  { id: "ARCHIVED", label: "Archiv", tone: "bg-slate-100 text-slate-500" },
];

const urgencyBadge = (urgency?: string | null, emergencyFlag?: boolean) => {
  const upper = (urgency || "").toUpperCase();
  if (emergencyFlag || upper === "EMERGENCY" || upper === "HIGH") {
    return <Badge className="bg-red-600 text-white">Notfall</Badge>;
  }
  if (upper === "MEDIUM") return <Badge className="bg-amber-500 text-white">Mittel</Badge>;
  if (upper === "LOW") return <Badge className="bg-emerald-600 text-white">Niedrig</Badge>;
  return <Badge variant="secondary">Unbekannt</Badge>;
};

const formatDateTime = (value?: string | null) => {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return format(date, "dd.MM.yyyy HH:mm");
};

const getAddressText = (addressJson: any) => {
  if (!addressJson) return null;
  if (typeof addressJson === "string") return addressJson;
  if (typeof addressJson === "object") return addressJson.address || null;
  return null;
};

const renderPreferredWindows = (preferred: any) => {
  if (!preferred) return "—";
  if (Array.isArray(preferred)) return preferred.join(", ");
  if (typeof preferred === "object") return Object.values(preferred).join(", ");
  return String(preferred);
};

export const RequestsPage = () => {
  const { user } = useAuth();
  const [requests, setRequests] = useState<RequestRow[]>([]);
  const [loading, setLoading] = useState(false);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [detail, setDetail] = useState<RequestDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [statusNote, setStatusNote] = useState("");
  const [createDraft, setCreateDraft] = useState({
    customer_name: "",
    customer_phone: "",
    address: "",
    category: "",
    object_type: "",
    description: "",
    urgency: "MEDIUM",
    preferred_windows: "",
    emergency_flag: false,
  });

  const loadRequests = async () => {
    setLoading(true);
    try {
      const res = await api.get("/api/requests");
      setRequests(res.data || []);
    } finally {
      setLoading(false);
    }
  };

  const loadDetail = async (requestId: string) => {
    setDetailLoading(true);
    try {
      const res = await api.get(`/api/requests/${requestId}`);
      setDetail(res.data);
    } finally {
      setDetailLoading(false);
    }
  };

  const handleStatusUpdate = async (nextStatus: string) => {
    if (!detail) return;
    await api.patch(`/api/requests/${detail.id}`, {
      status: nextStatus,
      note: statusNote.trim() || undefined,
    });
    setStatusNote("");
    await loadRequests();
    await loadDetail(detail.id);
  };

  const handleCreateRequest = async () => {
    if (!user?.tenantId) return;
    const preferred = createDraft.preferred_windows
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean);
    const res = await api.post("/api/requests", {
      tenant_id: user.tenantId,
      customer_name: createDraft.customer_name || null,
      customer_phone: createDraft.customer_phone || null,
      address_json: createDraft.address ? { address: createDraft.address } : null,
      category: createDraft.category || null,
      object_type: createDraft.object_type || null,
      description: createDraft.description || null,
      urgency: createDraft.urgency || "MEDIUM",
      preferred_windows: preferred.length ? preferred : null,
      emergency_flag: Boolean(createDraft.emergency_flag),
      source: "WEB",
      status: "NEW",
    });
    setCreateDraft({
      customer_name: "",
      customer_phone: "",
      address: "",
      category: "",
      object_type: "",
      description: "",
      urgency: "MEDIUM",
      preferred_windows: "",
      emergency_flag: false,
    });
    setCreateOpen(false);
    await loadRequests();
    if (res.data?.id) {
      setActiveId(res.data.id);
    }
  };

  useEffect(() => {
    loadRequests();
  }, []);

  useEffect(() => {
    if (!activeId) {
      setDetail(null);
      return;
    }
    loadDetail(activeId);
  }, [activeId]);

  const grouped = useMemo(() => {
    const buckets: Record<string, RequestRow[]> = {};
    STATUS_COLUMNS.forEach((col) => {
      buckets[col.id] = [];
    });
    requests.forEach((item) => {
      const key = item.status || "NEW";
      if (!buckets[key]) buckets[key] = [];
      buckets[key].push(item);
    });
    return buckets;
  }, [requests]);

  const emergencyCount = requests.filter((r) => {
    const urgency = (r.urgency || "").toUpperCase();
    return r.emergency_flag || ["EMERGENCY", "HIGH"].includes(urgency);
  }).length;

  return (
    <div className="space-y-6">
      <PageToolbar
        title="Anfragen"
        subtitle="Triage, Angebote und Terminierung für Handwerksbetriebe."
        actions={
          <div className="flex items-center gap-2">
            <div className="hidden items-center gap-2 rounded-full border border-amber-200 bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-800 md:flex">
              <AlertTriangle className="h-3.5 w-3.5" /> {emergencyCount} Notfälle
            </div>
            <Button variant="primary" onClick={() => setCreateOpen(true)}>
              Neue Anfrage
            </Button>
            <Button variant="outline" onClick={loadRequests} disabled={loading}>
              Aktualisieren
            </Button>
          </div>
        }
      />

      <div className="grid gap-4 xl:grid-cols-4 md:grid-cols-2">
        {STATUS_COLUMNS.map((col) => (
          <div key={col.id} className="flex flex-col gap-3">
            <div className={cn("rounded-lg border px-3 py-2 text-sm font-semibold", col.tone)}>
              {col.label} <span className="ml-2 text-xs opacity-70">{grouped[col.id]?.length || 0}</span>
            </div>
            <div className="flex flex-col gap-3">
              {(grouped[col.id] || []).map((item) => (
                <button
                  key={item.id}
                  className={cn(
                    "w-full rounded-xl border border-slate-200 bg-white p-3 text-left shadow-sm transition hover:border-slate-300 hover:shadow",
                    item.id === activeId && "border-slate-900 ring-1 ring-slate-900/10",
                  )}
                  onClick={() => setActiveId(item.id)}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="text-sm font-semibold text-slate-900">
                        {item.customer_name || "Unbekannter Kunde"}
                      </p>
                      <p className="text-xs text-slate-500">{item.category || "Allgemein"}</p>
                    </div>
                    {urgencyBadge(item.urgency, item.emergency_flag)}
                  </div>
                  <p className="mt-2 line-clamp-3 text-xs text-slate-600">
                    {item.description || "Keine Beschreibung hinterlegt."}
                  </p>
                  <div className="mt-3 flex items-center justify-between text-xs text-slate-400">
                    <span>{item.object_type || "—"}</span>
                    <span>{formatDateTime(item.created_at)}</span>
                  </div>
                </button>
              ))}
              {(grouped[col.id] || []).length === 0 ? (
                <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50 px-3 py-6 text-center text-xs text-slate-400">
                  Keine Anfragen
                </div>
              ) : null}
            </div>
          </div>
        ))}
      </div>

      <Sheet open={Boolean(activeId)} onOpenChange={(open) => (!open ? setActiveId(null) : null)}>
        <SheetContent side="right" className="w-full max-w-lg overflow-y-auto">
          <div className="space-y-6 p-6">
            {detailLoading || !detail ? (
              <div className="text-sm text-slate-500">Lade Anfrage…</div>
            ) : (
              <>
                <div className="space-y-1">
                  <p className="text-xs uppercase tracking-wide text-slate-400">Anfrage {detail.id}</p>
                  <h2 className="text-xl font-semibold text-slate-900">{detail.customer_name || "Unbekannter Kunde"}</h2>
                  <div className="flex items-center gap-2">{urgencyBadge(detail.urgency, detail.emergency_flag)}</div>
                </div>

                <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm text-slate-700">
                  <div className="flex items-center gap-2">
                    <User className="h-4 w-4 text-slate-400" />
                    <span>{detail.customer_name || "Kein Name"}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <Phone className="h-4 w-4 text-slate-400" />
                    <span>{detail.customer_phone || "Keine Telefonnummer"}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <MapPin className="h-4 w-4 text-slate-400" />
                    <span>{getAddressText(detail.address_json) || "Keine Adresse"}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <Clock className="h-4 w-4 text-slate-400" />
                    <span>Verfügbarkeit: {renderPreferredWindows(detail.preferred_windows)}</span>
                  </div>
                </div>

                <div className="space-y-2">
                  <h3 className="text-sm font-semibold text-slate-900">Problem</h3>
                  <p className="text-sm text-slate-700">{detail.description || "Keine Beschreibung hinterlegt."}</p>
                </div>

                <div className="space-y-2">
                  <h3 className="text-sm font-semibold text-slate-900">Details</h3>
                  <div className="grid gap-2 text-sm text-slate-600">
                    <div>Gewerk: {detail.category || "—"}</div>
                    <div>Objekt: {detail.object_type || "—"}</div>
                    <div>Status: {detail.status}</div>
                    <div>Quelle: {detail.source || "—"}</div>
                    <div>Erstellt: {formatDateTime(detail.created_at)}</div>
                    <div>Aktualisiert: {formatDateTime(detail.updated_at)}</div>
                  </div>
                </div>

                <div className="space-y-3">
                  <h3 className="text-sm font-semibold text-slate-900">Status wechseln</h3>
                  <div className="flex flex-wrap gap-2">
                    {STATUS_COLUMNS.map((col) => (
                      <Button
                        key={col.id}
                        variant={detail.status === col.id ? "primary" : "secondary"}
                        size="sm"
                        onClick={() => handleStatusUpdate(col.id)}
                      >
                        {col.label}
                      </Button>
                    ))}
                  </div>
                  <Textarea
                    value={statusNote}
                    onChange={(event) => setStatusNote(event.target.value)}
                    placeholder="Optionale Notiz für die Historie"
                  />
                </div>

                <div className="space-y-3">
                  <h3 className="text-sm font-semibold text-slate-900">Fotos</h3>
                  {detail.attachments?.length ? (
                    <div className="grid grid-cols-2 gap-3">
                      {detail.attachments.map((item) => (
                        <a
                          key={item.id}
                          href={item.media_url}
                          target="_blank"
                          rel="noreferrer"
                          className="group relative overflow-hidden rounded-lg border border-slate-200 bg-white"
                        >
                          {item.media_type?.startsWith("image") ? (
                            <img
                              src={item.media_url}
                              alt={item.label || "Foto"}
                              className="h-32 w-full object-cover transition group-hover:scale-105"
                            />
                          ) : (
                            <div className="flex h-32 items-center justify-center text-xs text-slate-500">Datei öffnen</div>
                          )}
                        </a>
                      ))}
                    </div>
                  ) : (
                    <p className="text-sm text-slate-500">Keine Fotos hochgeladen.</p>
                  )}
                </div>

                <div className="space-y-2">
                  <h3 className="text-sm font-semibold text-slate-900">Historie</h3>
                  {detail.history?.length ? (
                    <div className="space-y-2">
                      {detail.history.map((entry) => (
                        <div key={entry.id} className="rounded-lg border border-slate-200 bg-white p-3 text-xs">
                          <div className="flex items-center justify-between text-slate-500">
                            <span>{entry.note || entry.to_status}</span>
                            <span>{formatDateTime(entry.created_at)}</span>
                          </div>
                          <div className="mt-1 text-slate-700">
                            {entry.from_status ? `${entry.from_status} → ` : ""}
                            {entry.to_status}
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-sm text-slate-500">Noch keine Statushistorie.</p>
                  )}
                </div>
              </>
            )}
          </div>
        </SheetContent>
      </Sheet>

      <Sheet open={createOpen} onOpenChange={setCreateOpen}>
        <SheetContent side="right" className="w-full max-w-lg overflow-y-auto">
          <div className="space-y-6 p-6">
            <div className="space-y-1">
              <p className="text-xs uppercase tracking-wide text-slate-400">Neue Anfrage</p>
              <h2 className="text-xl font-semibold text-slate-900">Anfrage erfassen</h2>
              <p className="text-sm text-slate-500">Ideal für Telefonate oder Walk-ins.</p>
            </div>
            <div className="grid gap-4">
              <div>
                <label className="text-xs font-semibold text-slate-500">Kunde</label>
                <Input
                  value={createDraft.customer_name}
                  onChange={(event) => setCreateDraft((prev) => ({ ...prev, customer_name: event.target.value }))}
                  placeholder="z.B. Frau Müller"
                />
              </div>
              <div>
                <label className="text-xs font-semibold text-slate-500">Telefon</label>
                <Input
                  value={createDraft.customer_phone}
                  onChange={(event) => setCreateDraft((prev) => ({ ...prev, customer_phone: event.target.value }))}
                  placeholder="z.B. 49123456789"
                />
              </div>
              <div>
                <label className="text-xs font-semibold text-slate-500">Adresse</label>
                <Input
                  value={createDraft.address}
                  onChange={(event) => setCreateDraft((prev) => ({ ...prev, address: event.target.value }))}
                  placeholder="Straße, PLZ Ort"
                />
              </div>
              <div className="grid gap-3 md:grid-cols-2">
                <div>
                  <label className="text-xs font-semibold text-slate-500">Gewerk</label>
                  <Input
                    value={createDraft.category}
                    onChange={(event) => setCreateDraft((prev) => ({ ...prev, category: event.target.value }))}
                    placeholder="Sanitär, Heizung, Elektro"
                  />
                </div>
                <div>
                  <label className="text-xs font-semibold text-slate-500">Objekt</label>
                  <Input
                    value={createDraft.object_type}
                    onChange={(event) => setCreateDraft((prev) => ({ ...prev, object_type: event.target.value }))}
                    placeholder="Boiler, Rohr, Sicherung"
                  />
                </div>
              </div>
              <div>
                <label className="text-xs font-semibold text-slate-500">Problem</label>
                <Textarea
                  value={createDraft.description}
                  onChange={(event) => setCreateDraft((prev) => ({ ...prev, description: event.target.value }))}
                  placeholder="Kurz beschreiben, was passiert ist."
                />
              </div>
              <div className="grid gap-3 md:grid-cols-2">
                <div>
                  <label className="text-xs font-semibold text-slate-500">Dringlichkeit</label>
                  <Input
                    value={createDraft.urgency}
                    onChange={(event) => setCreateDraft((prev) => ({ ...prev, urgency: event.target.value }))}
                    placeholder="LOW / MEDIUM / HIGH / EMERGENCY"
                  />
                </div>
                <div>
                  <label className="text-xs font-semibold text-slate-500">Zeitfenster</label>
                  <Input
                    value={createDraft.preferred_windows}
                    onChange={(event) =>
                      setCreateDraft((prev) => ({ ...prev, preferred_windows: event.target.value }))
                    }
                    placeholder="z.B. Mo Vormittag, Di Nachmittag"
                  />
                </div>
              </div>
              <label className="flex items-center gap-2 text-sm text-slate-700">
                <Checkbox
                  checked={createDraft.emergency_flag}
                  onCheckedChange={(checked) =>
                    setCreateDraft((prev) => ({ ...prev, emergency_flag: Boolean(checked) }))
                  }
                />
                Notfall markieren
              </label>
              <Button variant="primary" onClick={handleCreateRequest} disabled={!user?.tenantId}>
                Anfrage speichern
              </Button>
              {!user?.tenantId ? (
                <p className="text-xs text-slate-500">Kein Tenant aktiv. Bitte neu anmelden.</p>
              ) : null}
            </div>
          </div>
        </SheetContent>
      </Sheet>
    </div>
  );
};
