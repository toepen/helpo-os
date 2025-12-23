import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { AlertTriangle, Check, Loader2, Lock } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { useTenantSettings } from "@/hooks/use-tenant-settings";

type DraftItem = {
  category: string;
  name: string;
  description?: string;
  price_cents: number;
};

export const MenuImportWizard = () => {
  const { data: settings } = useTenantSettings();
  const [file, setFile] = useState<File | null>(null);
  const [draftItems, setDraftItems] = useState<DraftItem[]>([]);
  const [step, setStep] = useState<"UPLOAD" | "REVIEW">("UPLOAD");

  const parseMutation = useMutation({
    mutationFn: async (f: File) => {
      const formData = new FormData();
      formData.append("file", f);
      return (
        await api.post("/api/onboarding/parse-menu-image", formData, {
          timeout: 60000,
        })
      ).data as { items: DraftItem[] };
    },
    onSuccess: (data) => {
      setDraftItems(data.items);
      setStep("REVIEW");
    },
  });

  const saveMutation = useMutation({
    mutationFn: async (items: DraftItem[]) => {
      await api.post("/api/menu/batch", items);
    },
    onSuccess: () => {
      setStep("UPLOAD");
      setDraftItems([]);
    },
  });

  if (!(settings?.feature_flags?.menu_upload_csv ?? true)) {
    return (
      <div className="p-5 rounded-2xl text-center text-slate-500 bg-slate-50">
        <div className="mx-auto mb-2 flex h-10 w-10 items-center justify-center rounded-full bg-white text-slate-400 shadow-sm">
          <Lock className="h-5 w-5" />
        </div>
        Menü-Import ist deaktiviert. Aktiviere „Menu: Import/Upload“ in den Einstellungen.
      </div>
    );
  }

  if (step === "UPLOAD") {
    return (
      <div className="p-5 rounded-2xl text-center bg-white shadow-sm">
        <h2 className="text-base font-semibold mb-2">Speisekarte hochladen</h2>
        <p className="text-slate-500 mb-2">Mach ein Foto von deinem Flyer oder lade ein PDF hoch.</p>
        <Input type="file" accept="image/*,.pdf" onChange={(e) => setFile(e.target.files?.[0] || null)} />
        <Button className="mt-3" disabled={!file || parseMutation.isPending} onClick={() => file && parseMutation.mutate(file)}>
          {parseMutation.isPending ? <Loader2 className="animate-spin mr-2" /> : null}
          Automatisch importieren
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="bg-yellow-50 p-3 rounded-lg flex gap-2 items-start">
        <AlertTriangle className="text-yellow-600 shrink-0" />
        <p className="text-sm text-yellow-800">
          Wir haben {draftItems.length} Artikel gefunden. Bitte prüfe kurz die Preise, bevor wir speichern.
        </p>
      </div>

      <div className="grid gap-2 max-h-[60vh] overflow-y-auto">
        {draftItems.map((item, idx) => (
          <div key={idx} className="flex gap-2 items-center p-2 rounded-lg bg-white shadow-sm">
            <Input
              value={item.name}
              onChange={(e) => {
                const newItems = [...draftItems];
                newItems[idx].name = e.target.value;
                setDraftItems(newItems);
              }}
              className="font-bold"
            />
            <Input
              value={(item.price_cents / 100).toFixed(2)}
              onChange={(e) => {
                const newItems = [...draftItems];
                const val = parseFloat(e.target.value.replace(",", "."));
                newItems[idx].price_cents = Math.round((isNaN(val) ? 0 : val) * 100);
                setDraftItems(newItems);
              }}
              className="w-24 text-right"
            />
            <span className="text-sm text-slate-500">€</span>
          </div>
        ))}
      </div>

      <div className="flex justify-end gap-2">
        <Button variant="outline" onClick={() => setStep("UPLOAD")}>
          Abbrechen
        </Button>
        <Button onClick={() => saveMutation.mutate(draftItems)} disabled={saveMutation.isPending}>
          {saveMutation.isPending ? <Loader2 className="animate-spin mr-2 h-4 w-4" /> : <Check className="mr-2 h-4 w-4" />}
          Alle Speichern & Veröffentlichen
        </Button>
      </div>
    </div>
  );
};
