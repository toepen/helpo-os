import { Link } from "react-router-dom";
import { ExternalLink, Printer, QrCode, Smartphone } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import QRCode from "qrcode";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { useTenantSettings } from "@/hooks/use-tenant-settings";
import { buildTestOrder, normalizePrintingConfig, printReceipt } from "@/lib/printing";

export const PrinterSetupPage = () => {
  const { data: settings } = useTenantSettings();
  const config = normalizePrintingConfig(settings?.feature_flags);
  const [rawbtQr, setRawbtQr] = useState<string | null>(null);
  const [dashboardQr, setDashboardQr] = useState<string | null>(null);
  const rawbtUrl = "https://play.google.com/store/apps/details?id=ru.a402d.rawbtprinter";
  const dashboardUrl = useMemo(() => {
    if (typeof window === "undefined") return "/dashboard/printing";
    return `${window.location.origin}/dashboard/printing`;
  }, []);

  useEffect(() => {
    let active = true;
    const makeQr = async (url: string, setter: (v: string | null) => void) => {
      try {
        const img = await QRCode.toDataURL(url, {
          margin: 1,
          width: 180,
          color: { dark: "#0f172a", light: "#ffffff" },
        });
        if (active) setter(img);
      } catch {
        if (active) setter(null);
      }
    };
    makeQr(rawbtUrl, setRawbtQr);
    makeQr(dashboardUrl, setDashboardQr);
    return () => {
      active = false;
    };
  }, [dashboardUrl]);

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="text-sm font-semibold text-slate-900">Drucker einrichten</p>
          <p className="text-xs text-slate-500">
            In 5 Minuten zum ersten Küchenbon (RawBT oder Browser).
          </p>
        </div>
        <Link to="/dashboard/settings" className="text-xs font-semibold text-slate-500 hover:text-slate-700">
          Zurück zu Einstellungen
        </Link>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Printer className="h-4 w-4" />
            Schnellstart (Android + RawBT)
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-3 text-sm text-slate-600">
          <ol className="list-decimal pl-5 space-y-2">
            <li>Android Tablet laden &amp; Bluetooth einschalten.</li>
            <li>Thermo‑Drucker einschalten und koppeln.</li>
            <li>App „RawBT Print Service“ installieren.</li>
            <li>Im Helpo‑Dashboard „Drucker aktivieren“ und Testdruck auslösen.</li>
          </ol>
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => {
                printReceipt(
                  buildTestOrder(),
                  {
                    ...config,
                    imprintText: settings?.address_imprint || "",
                    vatRate: settings?.vat_rate_percent ?? 19,
                    enabled: true,
                  },
                );
              }}
            >
              Testdruck starten
            </Button>
            <a
              className="inline-flex items-center gap-1 text-xs font-semibold text-slate-500 hover:text-slate-700"
              href={rawbtUrl}
              target="_blank"
              rel="noreferrer"
            >
              RawBT im Play Store <ExternalLink className="h-3 w-3" />
            </a>
          </div>
          <div className="grid gap-4 md:grid-cols-2">
            <div className="rounded-xl border border-slate-200 bg-white p-3 text-center">
              <div className="flex items-center justify-center gap-2 text-xs font-semibold text-slate-500">
                <QrCode className="h-3 w-3" />
                RawBT QR
              </div>
              {rawbtQr ? (
                <img src={rawbtQr} alt="RawBT QR" className="mx-auto mt-2 h-32 w-32 rounded-lg" />
              ) : (
                <div className="mt-2 text-xs text-slate-400">QR nicht verfügbar</div>
              )}
              <div className="mt-2 text-[11px] text-slate-400">Scan zum Installieren</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-3 text-center">
              <div className="flex items-center justify-center gap-2 text-xs font-semibold text-slate-500">
                <QrCode className="h-3 w-3" />
                Dashboard QR
              </div>
              {dashboardQr ? (
                <img src={dashboardQr} alt="Dashboard QR" className="mx-auto mt-2 h-32 w-32 rounded-lg" />
              ) : (
                <div className="mt-2 text-xs text-slate-400">QR nicht verfügbar</div>
              )}
              <div className="mt-2 text-[11px] text-slate-400">Scan für Drucker-Setup</div>
            </div>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Smartphone className="h-4 w-4" />
            Browser‑Fallback
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-3 text-sm text-slate-600">
          <p>
            Wenn kein Android verfügbar ist, kannst du den Browser‑Druck nutzen. Der Bon wird als
            Druckdialog geöffnet.
          </p>
          <ul className="list-disc pl-5 space-y-1">
            <li>Drucker im System einrichten.</li>
            <li>„Drucker‑Modus: Browser drucken“ auswählen.</li>
          </ul>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Troubleshooting</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2 text-sm text-slate-600">
          <p>Kein Ausdruck?</p>
          <ul className="list-disc pl-5 space-y-1">
            <li>RawBT geöffnet und Standard‑Drucker gewählt?</li>
            <li>Bluetooth‑Drucker gekoppelt und eingeschaltet?</li>
            <li>Android blockiert Pop‑ups? Erlaube Links vom Dashboard.</li>
          </ul>
        </CardContent>
      </Card>
    </div>
  );
};
