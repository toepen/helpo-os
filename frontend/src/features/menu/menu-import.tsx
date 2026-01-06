import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, FileImage, FileText, Link2, Loader2, UploadCloud } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useTenantSettings } from "@/hooks/use-tenant-settings";

type DraftItem = {
  category: string;
  name: string;
  description?: string;
  price_cents: number;
  image_url?: string;
};

type MenuImportWizardProps = {
  onManualAdd?: () => void;
};

type UrlPreview = {
  url: string;
  content_type?: string;
  content_length?: number | null;
  filename?: string | null;
};

type CsvPreview = {
  headers: string[];
  rows: string[][];
  delimiter: string;
  mapping?: {
    name?: string;
    price?: string;
    category?: string;
    description?: string;
  };
};

export const MenuImportWizard = ({ onManualAdd }: MenuImportWizardProps) => {
  const queryClient = useQueryClient();
  const { data: settings } = useTenantSettings();
  const [file, setFile] = useState<File | null>(null);
  const [url, setUrl] = useState("");
  const [draftItems, setDraftItems] = useState<DraftItem[]>([]);
  const [step, setStep] = useState<"SOURCE" | "REVIEW">("SOURCE");
  const [sourceType, setSourceType] = useState<"file" | "url" | "csv" | null>(null);
  const [preview, setPreview] = useState<UrlPreview | null>(null);
  const [previewError, setPreviewError] = useState("");
  const [importError, setImportError] = useState("");
  const [csvPreview, setCsvPreview] = useState<CsvPreview | null>(null);
  const [isStreaming, setIsStreaming] = useState(false);
  const [streamStage, setStreamStage] = useState<"start" | "text" | "vision" | "vision_enrich" | null>(null);
  const [streamProgress, setStreamProgress] = useState<{ current: number; total: number; stage?: string } | null>(null);
  const [csvMapping, setCsvMapping] = useState({
    name: "",
    price: "",
    category: "",
    description: "",
  });
  const [csvWarnings, setCsvWarnings] = useState<string[]>([]);
  const streamRef = useRef<EventSource | null>(null);
  const streamDoneRef = useRef(false);
  const [uploadingIndices, setUploadingIndices] = useState<number[]>([]);
  const [bulkMessage, setBulkMessage] = useState("");
  const [isBulkUploading, setIsBulkUploading] = useState(false);

  const uploadItemImage = useMutation({
    mutationFn: async ({ file }: { file: File; idx: number }) => {
      const formData = new FormData();
      formData.append("file", file);
      return (await api.post("/api/menu/item-image", formData)).data as { image_url: string };
    },
    onSuccess: (data, variables) => {
      setDraftItems((prev) => {
        const next = [...prev];
        const idx = variables.idx;
        if (typeof idx === "number" && next[idx]) {
          next[idx] = { ...next[idx], image_url: data.image_url };
        }
        return next;
      });
      setUploadingIndices((prev) => prev.filter((id) => id !== variables.idx));
    },
    onError: (_err, variables) => {
      setUploadingIndices((prev) => prev.filter((id) => id !== variables.idx));
      setImportError("Bild konnte nicht hochgeladen werden.");
    },
  });

  const setUploading = (idx: number, isUploading: boolean) => {
    setUploadingIndices((prev) => {
      if (isUploading) {
        if (prev.includes(idx)) return prev;
        return [...prev, idx];
      }
      return prev.filter((id) => id !== idx);
    });
  };

  const normalizeName = (value: string) =>
    value
      .toLowerCase()
      .replace(/\.[a-z0-9]+$/i, "")
      .replace(/[^a-z0-9]+/g, "")
      .trim();

  const handleBulkFiles = async (files: FileList | null) => {
    if (!files || !files.length) return;
    setBulkMessage("");
    setIsBulkUploading(true);
    const fileEntries = Array.from(files).map((file) => ({
      file,
      key: normalizeName(file.name),
    }));
    let matched = 0;
    let unmatched = 0;
    for (let idx = 0; idx < draftItems.length; idx += 1) {
      const item = draftItems[idx];
      const itemKey = normalizeName(item.name || "");
      if (!itemKey) continue;
      const match =
        fileEntries.find((entry) => entry.key === itemKey) ||
        fileEntries.find((entry) => entry.key.includes(itemKey)) ||
        fileEntries.find((entry) => itemKey.includes(entry.key));
      if (!match) {
        unmatched += 1;
        continue;
      }
      matched += 1;
      setUploading(idx, true);
      try {
        await uploadItemImage.mutateAsync({ file: match.file, idx });
      } catch {
        // handled in mutation
      }
    }
    setBulkMessage(`Bilder zugeordnet: ${matched}. Ohne Treffer: ${unmatched}.`);
    setIsBulkUploading(false);
  };

  const startStream = async (jobId: string, streamToken: string, streamSig: string) => {
    const ticketResp = await api.post("/api/onboarding/menu-import/ticket", {
      job_id: jobId,
      stream_token: streamToken,
      stream_sig: streamSig,
    });
    const ticket = ticketResp?.data?.ticket;
    if (!ticket) {
      throw new Error("Kein Stream-Ticket erhalten.");
    }
    const baseUrl = api.defaults.baseURL || "";
    const params = new URLSearchParams({ ticket });
    const url = `${baseUrl}/api/onboarding/menu-import/stream/${jobId}?${params.toString()}`;
    streamRef.current?.close();
    const es = new EventSource(url);
    streamRef.current = es;
    streamDoneRef.current = false;

    es.addEventListener("status", (event) => {
      try {
        const data = JSON.parse((event as MessageEvent).data);
        setStreamStage(data.stage || null);
      } catch {
        setStreamStage(null);
      }
    });
    es.addEventListener("progress", (event) => {
      try {
        const data = JSON.parse((event as MessageEvent).data);
        setStreamProgress({ current: data.current, total: data.total, stage: data.stage });
      } catch {
        setStreamProgress(null);
      }
    });
    es.addEventListener("items", (event) => {
      try {
        const data = JSON.parse((event as MessageEvent).data);
        if (data?.items?.length) {
          setDraftItems((prev) => [...prev, ...data.items]);
        }
      } catch {
        // ignore malformed chunks
      }
    });
    es.addEventListener("items_patch", (event) => {
      try {
        const data = JSON.parse((event as MessageEvent).data);
        if (data?.items?.length) {
          setDraftItems((prev) => {
            const next = [...prev];
            data.items.forEach((patch: DraftItem) => {
              const patchName = normalizeName(patch.name || "");
              const patchCategory = normalizeName(patch.category || "");
              const idx = next.findIndex((item) => {
                const nameMatch = normalizeName(item.name || "") === patchName;
                const categoryMatch = normalizeName(item.category || "") === patchCategory;
                if (!nameMatch) return false;
                if (patchCategory && !categoryMatch) return false;
                if (item.price_cents && patch.price_cents && item.price_cents !== patch.price_cents) return false;
                return true;
              });
              if (idx >= 0) {
                next[idx] = { ...next[idx], image_url: patch.image_url || next[idx].image_url };
              } else {
                next.push(patch);
              }
            });
            return next;
          });
        }
      } catch {
        // ignore malformed chunks
      }
    });
    es.addEventListener("done", () => {
      setIsStreaming(false);
      setStreamStage(null);
      setStreamProgress(null);
      streamDoneRef.current = true;
      es.close();
    });
    es.addEventListener("error", (event) => {
      if (streamDoneRef.current) {
        es.close();
        return;
      }
      const msg = (event as MessageEvent)?.data;
      if (msg) {
        try {
          const data = JSON.parse(msg);
          setImportError(data?.detail || "Import fehlgeschlagen. Bitte versuche es erneut.");
        } catch {
          setImportError("Import fehlgeschlagen. Bitte versuche es erneut.");
        }
      } else {
        setImportError("Import fehlgeschlagen. Bitte versuche es erneut.");
      }
      setIsStreaming(false);
      setStreamStage(null);
      setStreamProgress(null);
      es.close();
    });
  };

  useEffect(() => {
    return () => {
      streamRef.current?.close();
      streamRef.current = null;
    };
  }, []);

  const parseUpload = useMutation({
    mutationFn: async (f: File) => {
      const formData = new FormData();
      formData.append("file", f);
      return (
        await api.post("/api/onboarding/parse-menu-upload", formData, {
          timeout: 120000,
        })
      ).data as { items: DraftItem[] };
    },
    onSuccess: (data) => {
      setDraftItems(data.items || []);
      setStep("REVIEW");
      setImportError("");
    },
    onError: (err: any) => {
      const detail = err?.response?.data?.detail;
      setImportError(detail || "Import fehlgeschlagen. Bitte versuche es erneut.");
    },
  });

  const parseUploadStream = useMutation({
    mutationFn: async (f: File) => {
      const formData = new FormData();
      formData.append("file", f);
      return (await api.post("/api/onboarding/parse-menu-upload-stream", formData)).data as {
        job_id: string;
        stream_token: string;
        stream_sig: string;
      };
    },
    onSuccess: async (data) => {
      setDraftItems([]);
      setCsvWarnings([]);
      setStep("REVIEW");
      setImportError("");
      setIsStreaming(true);
      setStreamStage("start");
      setStreamProgress(null);
      try {
        await startStream(data.job_id, data.stream_token, data.stream_sig);
      } catch {
        setIsStreaming(false);
        if (file) parseUpload.mutate(file);
      }
    },
    onError: () => {
      if (file) parseUpload.mutate(file);
    },
  });

  const parseUrl = useMutation({
    mutationFn: async (link: string) =>
      (
        await api.post(
          "/api/onboarding/parse-menu-url",
          { url: link },
          {
            timeout: 120000,
          },
        )
      ).data as { items: DraftItem[] },
    onSuccess: (data) => {
      setDraftItems(data.items || []);
      setStep("REVIEW");
      setImportError("");
    },
    onError: (err: any) => {
      const detail = err?.response?.data?.detail;
      const friendly =
        detail && detail.includes("Speisekarte ist zu umfangreich")
          ? "Deine Speisekarte ist sehr lang. Bitte lade einzelne Seiten oder kleinere Dateien hoch."
          : detail;
      setPreviewError(friendly || "Link konnte nicht importiert werden.");
      setImportError(friendly || "Import fehlgeschlagen. Bitte versuche es erneut.");
    },
  });

  const parseUrlStream = useMutation({
    mutationFn: async (link: string) =>
      (await api.post("/api/onboarding/parse-menu-url-stream", { url: link })).data as {
        job_id: string;
        stream_token: string;
        stream_sig: string;
      },
    onSuccess: async (data) => {
      setDraftItems([]);
      setCsvWarnings([]);
      setStep("REVIEW");
      setImportError("");
      setIsStreaming(true);
      setStreamStage("start");
      setStreamProgress(null);
      try {
        await startStream(data.job_id, data.stream_token, data.stream_sig);
      } catch {
        setIsStreaming(false);
        if (url) parseUrl.mutate(url);
      }
    },
    onError: () => {
      if (url) parseUrl.mutate(url);
    },
  });

  const parseCsv = useMutation({
    mutationFn: async (f: File) => {
      const formData = new FormData();
      formData.append("file", f);
      if (csvPreview?.delimiter) formData.append("delimiter", csvPreview.delimiter);
      if (csvMapping.name) formData.append("map_name", csvMapping.name);
      if (csvMapping.price) formData.append("map_price", csvMapping.price);
      if (csvMapping.category) formData.append("map_category", csvMapping.category);
      if (csvMapping.description) formData.append("map_description", csvMapping.description);
      formData.append("save_mapping", "true");
      return (
        await api.post("/api/onboarding/parse-menu-csv", formData, {
          timeout: 60000,
        })
      ).data as { items: DraftItem[]; warnings?: { missing_name?: number; missing_price?: number } };
    },
    onSuccess: (data) => {
      setDraftItems(data.items || []);
      const warnings: string[] = [];
      if (data.warnings?.missing_name) {
        warnings.push(`${data.warnings.missing_name} Zeilen ohne Namen wurden übersprungen.`);
      }
      if (data.warnings?.missing_price) {
        warnings.push(`${data.warnings.missing_price} Preise fehlten oder waren ungültig.`);
      }
      setCsvWarnings(warnings);
      setStep("REVIEW");
      setImportError("");
    },
    onError: (err: any) => {
      const detail = err?.response?.data?.detail;
      setImportError(detail || "CSV Import fehlgeschlagen. Bitte prüfe das Format.");
    },
  });

  const previewUrl = useMutation({
    mutationFn: async (link: string) =>
      (
        await api.post(
          "/api/onboarding/menu-url-preview",
          { url: link },
          {
            timeout: 30000,
          },
        )
      ).data as UrlPreview,
    onSuccess: (data) => {
      setPreview(data);
      setPreviewError("");
    },
    onError: (err: any) => {
      setPreview(null);
      const detail = err?.response?.data?.detail;
      const friendly =
        detail && detail.includes("Speisekarte ist zu umfangreich")
          ? "Deine Speisekarte ist sehr lang. Bitte lade einzelne Seiten oder kleinere Dateien hoch."
          : detail;
      setPreviewError(friendly || "Link konnte nicht geprüft werden.");
    },
  });

  const saveMutation = useMutation({
    mutationFn: async (items: DraftItem[]) => {
      await api.post("/api/menu/batch", items);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["menu"] });
      setStep("SOURCE");
      setDraftItems([]);
      setFile(null);
      setUrl("");
      setSourceType(null);
    },
  });

  const currentSource = useMemo(() => settings?.menu_source?.current || {}, [settings?.menu_source]);
  const history = useMemo(() => settings?.menu_source?.history || [], [settings?.menu_source]);

  if (!(settings?.feature_flags?.menu_upload_csv ?? true)) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-5 text-center text-slate-500 shadow-sm">
        Menü-Import ist deaktiviert. Aktiviere „Menu: Import/Upload“ in den Einstellungen.
      </div>
    );
  }

  if (step === "REVIEW") {
    return (
      <div className="space-y-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
        <div>
          <p className="text-sm font-semibold text-slate-800">Import prüfen</p>
          <p className="text-xs text-slate-500">Bitte bestätige Namen, Kategorie und Preis.</p>
        </div>
        {isStreaming ? (
          <div className="rounded-xl border border-blue-100 bg-blue-50 px-3 py-2 text-xs text-blue-900">
            <div className="flex items-center gap-2">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              <span>
                Live-Import läuft
                {streamStage === "text"
                  ? " (Text wird erkannt)"
                  : streamStage === "vision"
                  ? " (Bilder werden erkannt)"
                  : streamStage === "vision_enrich"
                  ? " (Bilder werden ergänzt)"
                  : ""}
              </span>
            </div>
            {streamProgress?.total ? (
              <div className="mt-1 text-[11px] text-blue-700">
                {streamProgress.current} / {streamProgress.total} verarbeitet
              </div>
            ) : null}
          </div>
        ) : null}
        <div className="flex flex-wrap items-center gap-2">
          <label className="inline-flex cursor-pointer items-center rounded-md border border-slate-200 bg-white px-2 py-1 text-[11px] font-semibold text-slate-600 hover:bg-slate-50">
            <input
              type="file"
              accept="image/*"
              multiple
              className="hidden"
              onChange={(e) => {
                const files = e.target.files;
                e.currentTarget.value = "";
                handleBulkFiles(files);
              }}
            />
            {isBulkUploading ? "Bilder werden zugeordnet..." : "Bilder stapelweise zuordnen"}
          </label>
          {bulkMessage ? <span className="text-[11px] text-slate-500">{bulkMessage}</span> : null}
        </div>
        {importError ? (
          <div className="rounded-lg border border-rose-100 bg-rose-50 px-3 py-2 text-xs text-rose-700">
            <p>{importError}</p>
            {onManualAdd ? (
              <Button type="button" variant="outline" className="mt-2" onClick={onManualAdd}>
                Manuell starten
              </Button>
            ) : null}
          </div>
        ) : null}
        {csvWarnings.length ? (
          <div className="rounded-lg border border-amber-100 bg-amber-50 px-3 py-2 text-xs text-amber-800">
            {csvWarnings.map((warn) => (
              <div key={warn}>{warn}</div>
            ))}
          </div>
        ) : null}

        <div className="max-h-[52vh] space-y-2 overflow-y-auto pr-1">
          {draftItems.map((item, idx) => (
            <div key={idx} className="grid grid-cols-[72px_1fr_110px] gap-3 rounded-xl border border-slate-100 bg-slate-50 p-2">
              <div
                className="relative h-[72px] w-[72px] overflow-hidden rounded-lg border border-slate-200 bg-white"
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault();
                  const dropped = e.dataTransfer.files?.[0];
                  if (!dropped) return;
                  setUploading(idx, true);
                  uploadItemImage.mutate({ file: dropped, idx });
                }}
              >
                {item.image_url ? (
                  <img src={item.image_url} alt={item.name} className="h-full w-full object-cover" />
                ) : (
                  <div className="flex h-full w-full items-center justify-center text-[10px] text-slate-400">Kein Bild</div>
                )}
                {uploadingIndices.includes(idx) ? (
                  <div className="absolute inset-0 flex items-center justify-center bg-white/70 text-[10px] text-slate-600">
                    Upload...
                  </div>
                ) : null}
              </div>
              <div className="space-y-1">
                <Input
                  value={item.name}
                  onChange={(e) => {
                    const next = [...draftItems];
                    next[idx].name = e.target.value;
                    setDraftItems(next);
                  }}
                  className="text-sm font-semibold"
                />
                <Input
                  value={item.category || ""}
                  onChange={(e) => {
                    const next = [...draftItems];
                    next[idx].category = e.target.value;
                    setDraftItems(next);
                  }}
                  className="text-xs"
                  placeholder="Kategorie"
                />
                <Textarea
                  value={item.description || ""}
                  onChange={(e) => {
                    const next = [...draftItems];
                    next[idx].description = e.target.value;
                    setDraftItems(next);
                  }}
                  className="min-h-[60px] text-xs"
                  maxLength={255}
                  placeholder="Beschreibung"
                />
                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <label className="inline-flex cursor-pointer items-center rounded-md border border-slate-200 bg-white px-2 py-1 text-[11px] font-semibold text-slate-600 hover:bg-slate-50">
                    <input
                      type="file"
                      accept="image/*"
                      className="hidden"
                      onChange={(e) => {
                        const selected = e.target.files?.[0];
                        e.currentTarget.value = "";
                        if (!selected) return;
                        setUploading(idx, true);
                        uploadItemImage.mutate({ file: selected, idx });
                      }}
                    />
                    {uploadingIndices.includes(idx) ? "Lade Bild..." : "Bild ändern"}
                  </label>
                  {item.image_url ? (
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      onClick={() => {
                        const next = [...draftItems];
                        next[idx].image_url = undefined;
                        setDraftItems(next);
                      }}
                    >
                      Entfernen
                    </Button>
                  ) : null}
                </div>
              </div>
              <Input
                value={(item.price_cents / 100).toFixed(2)}
                onChange={(e) => {
                  const next = [...draftItems];
                  const val = parseFloat(e.target.value.replace(",", "."));
                  next[idx].price_cents = Math.round((isNaN(val) ? 0 : val) * 100);
                  setDraftItems(next);
                }}
                className="text-right text-sm"
              />
            </div>
          ))}
        </div>

        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={() => setStep("SOURCE")}>
            Zurück
          </Button>
          <Button onClick={() => saveMutation.mutate(draftItems)} disabled={saveMutation.isPending || isStreaming}>
            {saveMutation.isPending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Check className="mr-2 h-4 w-4" />}
            Speichern & veröffentlichen
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
      <div>
        <p className="text-sm font-semibold text-slate-800">Speisekarte importieren</p>
        <p className="text-xs text-slate-500">Wähle den schnellsten Weg – wir übernehmen den Rest.</p>
      </div>
      {importError ? (
        <div className="rounded-lg border border-rose-100 bg-rose-50 px-3 py-2 text-xs text-rose-700">
          <p>{importError}</p>
          {onManualAdd ? (
            <Button type="button" variant="outline" className="mt-2" onClick={onManualAdd}>
              Manuell starten
            </Button>
          ) : null}
        </div>
      ) : null}

      {currentSource?.type ? (
        <div className="rounded-xl border border-slate-100 bg-slate-50 px-3 py-2 text-xs text-slate-500">
          Aktuelle Quelle:{" "}
          <span className="font-semibold text-slate-700">
            {currentSource.type === "url" ? "Link" : "Upload"}
          </span>{" "}
          {currentSource.source_url || currentSource.filename ? (
            <span className="ml-1 truncate">{currentSource.source_url || currentSource.filename}</span>
          ) : null}
        </div>
      ) : null}

      {history.length ? (
        <div className="rounded-xl border border-slate-100 bg-white px-3 py-2 text-xs text-slate-500">
          <p className="mb-2 text-[11px] font-semibold uppercase text-slate-400">Letzte Quellen</p>
          <div className="space-y-1">
            {history.slice(0, 3).map((entry, idx) => (
              <div key={`${entry.updated_at}-${idx}`} className="flex items-center justify-between gap-2">
                <span className="truncate">
                  {entry.type === "url" ? "Link" : "Upload"} · {entry.source_url || entry.filename || "Unbekannt"}
                </span>
                <span className="text-[10px] text-slate-400">{entry.updated_at ? new Date(entry.updated_at).toLocaleDateString("de-DE") : ""}</span>
              </div>
            ))}
          </div>
        </div>
      ) : null}

      <div className="grid gap-2 sm:grid-cols-2">
        <button
          type="button"
          onClick={() => setSourceType("file")}
          className={cn(
            "rounded-xl border px-3 py-3 text-left transition",
            sourceType === "file"
              ? "border-[color:var(--accent-600)] bg-[color:var(--accent-50)]"
              : "border-slate-200 bg-white hover:border-slate-300",
          )}
        >
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-800">
            <UploadCloud className="h-4 w-4" />
            PDF oder Foto
          </div>
          <p className="mt-1 text-xs text-slate-500">Flyer abfotografieren oder PDF hochladen.</p>
        </button>

        <button
          type="button"
          onClick={() => setSourceType("url")}
          className={cn(
            "rounded-xl border px-3 py-3 text-left transition",
            sourceType === "url"
              ? "border-[color:var(--accent-600)] bg-[color:var(--accent-50)]"
              : "border-slate-200 bg-white hover:border-slate-300",
          )}
        >
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-800">
            <Link2 className="h-4 w-4" />
            Link zur Speisekarte
          </div>
          <p className="mt-1 text-xs text-slate-500">Website, Google Drive oder Lieferdienst.</p>
        </button>

        <button
          type="button"
          onClick={() => setSourceType("csv")}
          className={cn(
            "rounded-xl border px-3 py-3 text-left transition",
            sourceType === "csv"
              ? "border-[color:var(--accent-600)] bg-[color:var(--accent-50)]"
              : "border-slate-200 bg-white hover:border-slate-300",
          )}
        >
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-800">
            <FileText className="h-4 w-4" />
            CSV importieren
          </div>
          <p className="mt-1 text-xs text-slate-500">Spalten: name, price, category, description.</p>
        </button>
      </div>

      {sourceType === "file" ? (
        <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50 p-3">
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <FileImage className="h-4 w-4" /> JPG, PNG oder PDF
          </div>
          <Input type="file" accept="image/*,.pdf" onChange={(e) => setFile(e.target.files?.[0] || null)} />
          <Button
            type="button"
            className="mt-3"
            disabled={!file || parseUploadStream.isPending || parseUpload.isPending}
            onClick={() => file && parseUploadStream.mutate(file)}
          >
            {parseUploadStream.isPending || parseUpload.isPending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
            Automatisch importieren
          </Button>
        </div>
      ) : null}

      {sourceType === "url" ? (
        <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
          <Input
            placeholder="https://..."
            value={url}
            onChange={(e) => setUrl(e.target.value)}
          />
          <Button
            type="button"
            className="mt-3"
            variant="outline"
            disabled={!url.trim() || previewUrl.isPending}
            onClick={() => previewUrl.mutate(url.trim())}
          >
            {previewUrl.isPending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
            Link prüfen
          </Button>

          {preview ? (
            <div className="mt-3 rounded-lg border border-slate-100 bg-white px-3 py-2 text-xs text-slate-600">
              <div className="flex items-center justify-between gap-2">
                <span className="truncate">{preview.filename || preview.url}</span>
                <span className="text-[10px] text-slate-400">{preview.content_type || "Unbekannt"}</span>
              </div>
              {preview.content_length ? (
                <div className="text-[10px] text-slate-400">
                  Größe: {(preview.content_length / (1024 * 1024)).toFixed(2)} MB
                </div>
              ) : null}
              <Button
                type="button"
                className="mt-2"
                disabled={parseUrlStream.isPending || parseUrl.isPending}
                onClick={() => parseUrlStream.mutate(url.trim())}
              >
                {parseUrlStream.isPending || parseUrl.isPending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
                Link importieren
              </Button>
            </div>
          ) : null}
          {previewError ? <div className="mt-2 text-xs text-rose-600">{previewError}</div> : null}
        </div>
      ) : null}

      {sourceType === "csv" ? (
        <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
          <Input type="file" accept=".csv" onChange={(e) => setFile(e.target.files?.[0] || null)} />
          <div className="mt-3 flex flex-wrap gap-2">
            <Button
              type="button"
              variant="outline"
              disabled={!file || previewCsv.isPending}
              onClick={() => file && previewCsv.mutate(file)}
            >
              {previewCsv.isPending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
              CSV prüfen
            </Button>
            <Button
              type="button"
              disabled={!file || parseCsv.isPending || !csvPreview}
              onClick={() => file && parseCsv.mutate(file)}
            >
              {parseCsv.isPending ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : null}
              CSV importieren
            </Button>
            <Button
              type="button"
              variant="ghost"
              onClick={() => {
                const csv = "name,price,category,description\nPizza Salami,9.90,Pizza,Salami & Käse\nCola 0,33l,2.50,Getränke,\n";
                const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
                const link = document.createElement("a");
                link.href = URL.createObjectURL(blob);
                link.download = "speisekarte-template.csv";
                link.click();
                URL.revokeObjectURL(link.href);
              }}
            >
              Vorlage herunterladen
            </Button>
          </div>

          {csvPreview ? (
            <div className="mt-3 space-y-2 rounded-lg border border-slate-100 bg-white p-3 text-xs text-slate-600">
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                <label className="space-y-1">
                  <span className="text-[10px] uppercase text-slate-400">Name</span>
                  <select
                    className="w-full rounded-md border border-slate-200 px-2 py-1"
                    value={csvMapping.name}
                    onChange={(e) => setCsvMapping((prev) => ({ ...prev, name: e.target.value }))}
                  >
                    <option value="">Nicht zugeordnet</option>
                    {csvPreview.headers.map((header) => (
                      <option key={`name-${header}`} value={header}>
                        {header}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="space-y-1">
                  <span className="text-[10px] uppercase text-slate-400">Preis</span>
                  <select
                    className="w-full rounded-md border border-slate-200 px-2 py-1"
                    value={csvMapping.price}
                    onChange={(e) => setCsvMapping((prev) => ({ ...prev, price: e.target.value }))}
                  >
                    <option value="">Nicht zugeordnet</option>
                    {csvPreview.headers.map((header) => (
                      <option key={`price-${header}`} value={header}>
                        {header}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="space-y-1">
                  <span className="text-[10px] uppercase text-slate-400">Kategorie</span>
                  <select
                    className="w-full rounded-md border border-slate-200 px-2 py-1"
                    value={csvMapping.category}
                    onChange={(e) => setCsvMapping((prev) => ({ ...prev, category: e.target.value }))}
                  >
                    <option value="">Nicht zugeordnet</option>
                    {csvPreview.headers.map((header) => (
                      <option key={`category-${header}`} value={header}>
                        {header}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="space-y-1">
                  <span className="text-[10px] uppercase text-slate-400">Beschreibung</span>
                  <select
                    className="w-full rounded-md border border-slate-200 px-2 py-1"
                    value={csvMapping.description}
                    onChange={(e) => setCsvMapping((prev) => ({ ...prev, description: e.target.value }))}
                  >
                    <option value="">Nicht zugeordnet</option>
                    {csvPreview.headers.map((header) => (
                      <option key={`desc-${header}`} value={header}>
                        {header}
                      </option>
                    ))}
                  </select>
                </label>
              </div>

              <div>
                <div className="mb-1 text-[10px] uppercase text-slate-400">Vorschau</div>
                <div className="grid gap-1">
                  {csvPreview.rows.map((row, idx) => (
                    <div key={`row-${idx}`} className="grid grid-cols-4 gap-2 rounded-md bg-slate-50 px-2 py-1">
                      {row.slice(0, 4).map((cell, cellIdx) => (
                        <span key={`cell-${idx}-${cellIdx}`} className="truncate">
                          {cell || "-"}
                        </span>
                      ))}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          ) : null}
        </div>
      ) : null}

      

    </div>
  );
};
