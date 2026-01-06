import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileText, Trash2 } from "lucide-react";

import { api } from "@/lib/api";
import { PageToolbar } from "@/components/layout/page-toolbar";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useTenantSettings } from "@/hooks/use-tenant-settings";

type MenuItem = {
  id: number;
  name: string;
};

type FaqEntry = {
  id: number;
  question: string;
  answer: string;
  menu_item_id?: number | null;
  locale?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
};

export const FaqPage = () => {
  const queryClient = useQueryClient();
  const { data: settings } = useTenantSettings();
  const [query, setQuery] = useState("");
  const [menuItemFilter, setMenuItemFilter] = useState("all");
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [menuItemId, setMenuItemId] = useState("none");
  const [locale, setLocale] = useState("");
  const [error, setError] = useState("");
  const [docTitle, setDocTitle] = useState("");
  const [docLocale, setDocLocale] = useState("");
  const [docFile, setDocFile] = useState<File | null>(null);
  const [docUseVision, setDocUseVision] = useState(false);
  const [docError, setDocError] = useState("");

  const { data: menuItems } = useQuery({
    queryKey: ["menu"],
    queryFn: async () => (await api.get("/api/menu/items")).data as MenuItem[],
  });

  const { data: faqEntries, isLoading } = useQuery({
    queryKey: ["faq", query, menuItemFilter],
    queryFn: async () => {
      const params: Record<string, string> = {};
      if (query.trim()) params.q = query.trim();
      if (menuItemFilter !== "all") params.menu_item_id = menuItemFilter;
      return (await api.get("/api/faq", { params })).data as FaqEntry[];
    },
  });

  const { data: documents, isLoading: docsLoading } = useQuery({
    queryKey: ["knowledge-documents"],
    queryFn: async () =>
      (await api.get("/api/knowledge/documents")).data as {
        id: number;
        title: string;
        source_url?: string | null;
        file_name?: string | null;
        content_type?: string | null;
        locale?: string | null;
        created_at?: string | null;
      }[],
  });

  const uploadDocument = useMutation({
    mutationFn: async () => {
      if (!docFile) throw new Error("missing file");
      const form = new FormData();
      form.append("file", docFile);
      form.append("title", docTitle.trim() || docFile.name);
      if (docLocale.trim()) form.append("locale", docLocale.trim());
      if (docUseVision) form.append("use_vision", "true");
      await api.post("/api/knowledge/documents", form, {
        headers: { "Content-Type": "multipart/form-data" },
      });
    },
    onSuccess: () => {
      setDocTitle("");
      setDocLocale("");
      setDocFile(null);
      setDocError("");
      queryClient.invalidateQueries({ queryKey: ["knowledge-documents"] });
    },
    onError: (err: any) => {
      const detail = err?.response?.data?.detail;
      setDocError(detail || "Dokument konnte nicht hochgeladen werden.");
    },
  });

  const deleteDocument = useMutation({
    mutationFn: async (id: number) => {
      await api.delete(`/api/knowledge/documents/${id}`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["knowledge-documents"] });
    },
  });

  const createFaq = useMutation({
    mutationFn: async () => {
      await api.post("/api/faq", {
        question: question.trim(),
        answer: answer.trim(),
        menu_item_id: menuItemId === "none" ? null : Number(menuItemId),
        locale: locale.trim() || null,
      });
    },
    onSuccess: () => {
      setQuestion("");
      setAnswer("");
      setMenuItemId("none");
      setLocale("");
      setError("");
      queryClient.invalidateQueries({ queryKey: ["faq"] });
    },
    onError: (err: any) => {
      const detail = err?.response?.data?.detail;
      setError(detail || "Eintrag konnte nicht gespeichert werden.");
    },
  });

  const menuItemsById = useMemo(() => {
    const map = new Map<number, string>();
    (menuItems || []).forEach((item) => map.set(item.id, item.name));
    return map;
  }, [menuItems]);

  const filteredMenuItems = useMemo(
    () => (menuItems || []).slice().sort((a, b) => a.name.localeCompare(b.name)),
    [menuItems],
  );

  const { data: templates } = useQuery({
    queryKey: ["faq-templates"],
    queryFn: async () =>
      (await api.get("/api/faq/templates")).data as { id: number; question: string }[],
  });

  return (
    <div className="space-y-4">
      <PageToolbar title="Wissensbasis" subtitle="Häufige Fragen sammeln und konsistent beantworten." />

      <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-sm font-semibold text-slate-800">Systemdaten (aus Einstellungen)</p>
            <p className="text-xs text-slate-500">Diese Antworten sind automatisch aktiv.</p>
          </div>
          <Button asChild size="sm" variant="outline">
            <Link to="/dashboard/settings">Bearbeiten</Link>
          </Button>
        </div>
        <div className="grid gap-3 md:grid-cols-2">
          <div className="rounded-xl border border-slate-100 bg-slate-50/40 px-3 py-2">
            <div className="flex items-center justify-between text-[11px] font-semibold uppercase text-slate-500">
              <span>Öffnungszeiten</span>
              <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[10px] text-emerald-700">
                System
              </span>
            </div>
            <div className="text-sm text-slate-700">{settings?.opening_hours || "Noch nicht gesetzt."}</div>
          </div>
          <div className="rounded-xl border border-slate-100 bg-slate-50/40 px-3 py-2">
            <div className="flex items-center justify-between text-[11px] font-semibold uppercase text-slate-500">
              <span>Zahlungsmethoden</span>
              <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[10px] text-emerald-700">
                System
              </span>
            </div>
            <div className="text-sm text-slate-700">{settings?.payment_methods || "Noch nicht gesetzt."}</div>
          </div>
          <div className="rounded-xl border border-slate-100 bg-slate-50/40 px-3 py-2">
            <div className="flex items-center justify-between text-[11px] font-semibold uppercase text-slate-500">
              <span>Adresse / Impressum</span>
              <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[10px] text-emerald-700">
                System
              </span>
            </div>
            <div className="text-sm text-slate-700">{settings?.address_imprint || "Noch nicht gesetzt."}</div>
          </div>
          <div className="rounded-xl border border-slate-100 bg-slate-50/40 px-3 py-2">
            <div className="flex items-center justify-between text-[11px] font-semibold uppercase text-slate-500">
              <span>WhatsApp Nummer</span>
              <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[10px] text-emerald-700">
                System
              </span>
            </div>
            <div className="text-sm text-slate-700">{settings?.whatsapp_business_number || "Noch nicht gesetzt."}</div>
          </div>
        </div>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm space-y-3">
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-700">
          <FileText className="h-4 w-4" /> Neuer Eintrag
        </div>
        <div className="flex flex-wrap gap-2">
          {(templates || []).map((q) => (
            <button
              key={q.id}
              type="button"
              onClick={() => setQuestion(q.question)}
              className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-semibold text-slate-600 hover:border-slate-300"
            >
              {q.question}
            </button>
          ))}
        </div>
        <Input
          placeholder="Frage (z.B. Wie lange dauert eine Lieferung?)"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
        />
        <Textarea
          placeholder="Antwort (kurz und eindeutig)"
          value={answer}
          onChange={(e) => setAnswer(e.target.value)}
        />
        <div className="flex flex-wrap gap-3">
          <select
            value={menuItemId}
            onChange={(e) => setMenuItemId(e.target.value)}
            className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700"
          >
            <option value="none">Kein Menü-Artikel</option>
            {filteredMenuItems.map((item) => (
              <option key={item.id} value={String(item.id)}>
                {item.name}
              </option>
            ))}
          </select>
          <Input
            placeholder="Sprache (optional, z.B. de)"
            value={locale}
            onChange={(e) => setLocale(e.target.value)}
            className="w-40"
          />
          <Button
            onClick={() => createFaq.mutate()}
            disabled={!question.trim() || !answer.trim() || createFaq.isPending}
          >
            Speichern
          </Button>
        </div>
        {error ? <div className="text-xs text-rose-600">{error}</div> : null}
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm space-y-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-700">
          <FileText className="h-4 w-4" /> Dokumente
        </div>
        <div className="grid gap-3 md:grid-cols-[2fr_1fr_1fr]">
          <Input
            placeholder="Titel (z.B. Preisliste 2025)"
            value={docTitle}
            onChange={(e) => setDocTitle(e.target.value)}
          />
          <Input
            placeholder="Sprache (optional, z.B. de)"
            value={docLocale}
            onChange={(e) => setDocLocale(e.target.value)}
          />
        <Input
          type="file"
          accept=".pdf,.txt,.png,.jpg,.jpeg,.webp"
          onChange={(e) => setDocFile(e.target.files?.[0] || null)}
        />
      </div>
      <label className="flex items-center gap-2 text-xs text-slate-600">
        <input
          type="checkbox"
          checked={docUseVision}
          onChange={(e) => setDocUseVision(e.target.checked)}
          className="h-4 w-4 rounded border-slate-300"
        />
        LLM‑Vision nutzen, wenn OCR scheitert (nur ohne personenbezogene Daten)
      </label>
        <div className="flex items-center gap-2">
          <Button
            onClick={() => uploadDocument.mutate()}
            disabled={!docFile || uploadDocument.isPending}
          >
            Hochladen
          </Button>
          <span className="text-xs text-slate-500">PDF, TXT oder Bild (PNG/JPG/WebP), max 10MB. Keine personenbezogenen Daten.</span>
        </div>
        {docError ? <div className="text-xs text-rose-600">{docError}</div> : null}
        {docsLoading ? (
          <div className="text-sm text-slate-500">Lädt...</div>
        ) : (
          <div className="space-y-2">
            {(documents || []).length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-200 px-4 py-6 text-center text-sm text-slate-500">
                Noch keine Dokumente hochgeladen.
              </div>
            ) : null}
            {(documents || []).map((doc) => (
              <div
                key={doc.id}
                className="flex items-center justify-between rounded-xl border border-slate-100 bg-slate-50/40 px-3 py-2 text-sm"
              >
                <div className="min-w-0">
                  <div className="font-semibold text-slate-700 truncate">{doc.title}</div>
                  <div className="text-xs text-slate-400 truncate">
                    {doc.file_name || doc.content_type || "Dokument"}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <span className="rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[10px] text-amber-700">
                    Dokument
                  </span>
                  {doc.source_url ? (
                    <a
                      href={doc.source_url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-xs font-semibold text-[color:var(--accent-600)]"
                    >
                      Öffnen
                    </a>
                  ) : null}
                  <Button
                    variant="ghost"
                    size="icon"
                    className="text-slate-500 hover:text-rose-600"
                    onClick={() => {
                      if (window.confirm("Dokument wirklich löschen?")) {
                        deleteDocument.mutate(doc.id);
                      }
                    }}
                  >
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm space-y-4">
        <div className="flex flex-wrap gap-3 items-center">
          <Input
            placeholder="Suche nach Frage oder Antwort"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="min-w-[240px] flex-1"
          />
          <select
            value={menuItemFilter}
            onChange={(e) => setMenuItemFilter(e.target.value)}
            className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700"
          >
            <option value="all">Alle Artikel</option>
            {filteredMenuItems.map((item) => (
              <option key={item.id} value={String(item.id)}>
                {item.name}
              </option>
            ))}
          </select>
        </div>

        {isLoading ? (
          <div className="text-sm text-slate-500">Lädt...</div>
        ) : (
          <div className="space-y-3">
            {(faqEntries || []).length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-200 px-4 py-6 text-center text-sm text-slate-500">
                Noch keine Einträge. Lege oben deinen ersten Eintrag an.
              </div>
            ) : null}
            {(faqEntries || []).map((entry) => (
              <FaqRow
                key={entry.id}
                entry={entry}
                itemName={entry.menu_item_id ? menuItemsById.get(entry.menu_item_id) : null}
                menuItems={filteredMenuItems}
                onUpdated={() => queryClient.invalidateQueries({ queryKey: ["faq"] })}
                onDeleted={() => queryClient.invalidateQueries({ queryKey: ["faq"] })}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

const FaqRow = ({
  entry,
  itemName,
  menuItems,
  onUpdated,
  onDeleted,
}: {
  entry: FaqEntry;
  itemName?: string | null;
  menuItems: MenuItem[];
  onUpdated: () => void;
  onDeleted: () => void;
}) => {
  const [question, setQuestion] = useState(entry.question);
  const [answer, setAnswer] = useState(entry.answer);
  const [menuItemId, setMenuItemId] = useState(entry.menu_item_id ? String(entry.menu_item_id) : "none");
  const [locale, setLocale] = useState(entry.locale || "");
  const [error, setError] = useState("");
  const isDirty =
    question.trim() !== entry.question ||
    answer.trim() !== entry.answer ||
    (entry.menu_item_id ? String(entry.menu_item_id) : "none") !== menuItemId ||
    (entry.locale || "") !== locale;

  const updateFaq = useMutation({
    mutationFn: async () => {
      await api.patch(`/api/faq/${entry.id}`, {
        question: question.trim(),
        answer: answer.trim(),
        menu_item_id: menuItemId === "none" ? null : Number(menuItemId),
        locale: locale.trim() || null,
      });
    },
    onSuccess: () => {
      setError("");
      onUpdated();
    },
    onError: (err: any) => {
      const detail = err?.response?.data?.detail;
      setError(detail || "Eintrag konnte nicht aktualisiert werden.");
    },
  });

  const deleteFaq = useMutation({
    mutationFn: async () => {
      await api.delete(`/api/faq/${entry.id}`);
    },
    onSuccess: () => {
      onDeleted();
    },
  });

  return (
    <details className="group rounded-xl border border-slate-100 bg-slate-50/40">
      <summary className="flex cursor-pointer list-none items-start gap-4 px-4 py-3">
        <div className="flex-1 space-y-1">
          <div className="text-sm font-semibold text-slate-800">{entry.question}</div>
          <div className="text-xs text-slate-500 line-clamp-2">{entry.answer}</div>
          {itemName ? (
            <div className="text-[11px] text-slate-400">Menü-Artikel: {itemName}</div>
          ) : null}
        </div>
        <span className="rounded-full border border-blue-200 bg-blue-50 px-2 py-0.5 text-[10px] text-blue-700">
          FAQ
        </span>
        <Button
          variant="ghost"
          size="icon"
          className="text-slate-500 hover:text-rose-600"
          onClick={(e) => {
            e.preventDefault();
            if (window.confirm("Eintrag wirklich löschen?")) {
              deleteFaq.mutate();
            }
          }}
        >
          <Trash2 className="h-4 w-4" />
        </Button>
      </summary>
      <div className="border-t border-slate-100 bg-white px-4 py-4 space-y-3">
        <Input value={question} onChange={(e) => setQuestion(e.target.value)} />
        <Textarea value={answer} onChange={(e) => setAnswer(e.target.value)} />
        <div className="flex flex-wrap gap-3 items-center">
          <select
            value={menuItemId}
            onChange={(e) => setMenuItemId(e.target.value)}
            className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700"
          >
            <option value="none">Kein Menü-Artikel</option>
            {menuItems.map((item) => (
              <option key={item.id} value={String(item.id)}>
                {item.name}
              </option>
            ))}
          </select>
          <Input
            placeholder="Sprache (optional, z.B. de)"
            value={locale}
            onChange={(e) => setLocale(e.target.value)}
            className="w-40"
          />
          <Button onClick={() => updateFaq.mutate()} disabled={!isDirty || updateFaq.isPending}>
            Aktualisieren
          </Button>
          <Button
            variant="ghost"
            onClick={() => {
              setQuestion(entry.question);
              setAnswer(entry.answer);
              setMenuItemId(entry.menu_item_id ? String(entry.menu_item_id) : "none");
              setLocale(entry.locale || "");
              setError("");
            }}
            disabled={!isDirty}
          >
            Zurücksetzen
          </Button>
        </div>
        {error ? <div className="text-xs text-rose-600">{error}</div> : null}
      </div>
    </details>
  );
};
