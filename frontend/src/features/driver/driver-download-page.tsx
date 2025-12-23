import { useEffect, useMemo, useState } from "react";
import QRCode from "qrcode";

import { Button } from "@/components/ui/button";
import { useTenantSettings } from "@/hooks/use-tenant-settings";

export const DriverDownloadPage = () => {
  const { data: settings } = useTenantSettings();
  const [qrDataUrl, setQrDataUrl] = useState<string | null>(null);
  const downloadUrl = useMemo(() => {
    if (typeof window === "undefined") return "/driver/download";
    return `${window.location.origin}/driver/download`;
  }, []);
  const accent = settings?.ui_theme?.accent_color || "#22c55e";
  const brandName = settings?.ui_theme?.brand_name || "Helpo";

  useEffect(() => {
    let active = true;
    QRCode.toDataURL(downloadUrl, {
      margin: 1,
      width: 220,
      color: { dark: "#0f172a", light: "#ffffff" },
    })
      .then((url) => {
        if (!active) return;
        setQrDataUrl(url);
      })
      .catch(() => {
        if (!active) return;
        setQrDataUrl(null);
      });
    return () => {
      active = false;
    };
  }, [downloadUrl]);

  return (
    <div className="min-h-screen bg-slate-950 text-white flex items-center justify-center p-6">
      <div className="w-full max-w-xl rounded-3xl border border-white/10 bg-white/5 p-6 space-y-6">
        <div>
          <p className="text-xs uppercase tracking-[0.3em] text-slate-400">Driver App</p>
          <h1 className="text-2xl font-semibold tracking-tight">{brandName} Fahrer App</h1>
          <p className="mt-2 text-sm text-slate-300">
            Installiere die App fuer Live-Tracking und schnellere Updates.
          </p>
        </div>

        <div className="rounded-2xl border border-white/10 bg-white/5 p-4 space-y-2">
          <div className="text-xs uppercase tracking-[0.2em] text-slate-400">Android (APK)</div>
          <p className="text-sm text-slate-200">
            Lade die APK herunter und erlaube die Installation aus unbekannten Quellen.
          </p>
          <Button
            asChild
            className="w-full"
            style={{ backgroundColor: accent, color: "#0f172a" }}
          >
            <a href="/downloads/helpo-driver.apk">APK herunterladen</a>
          </Button>
          <p className="text-[11px] text-slate-400">
            Tipp: Einstellungen → Sicherheit → Unbekannte Apps zulassen.
          </p>
          {qrDataUrl ? (
            <div className="mt-4 flex flex-col items-center gap-2">
              <div className="text-[11px] uppercase tracking-[0.2em] text-slate-400">
                QR Code
              </div>
              <img
                src={qrDataUrl}
                alt="Driver App Download QR"
                className="h-40 w-40 rounded-xl bg-white p-2"
              />
              <div className="text-[11px] text-slate-400">{downloadUrl}</div>
            </div>
          ) : null}
        </div>

        <div className="rounded-2xl border border-white/10 bg-white/5 p-4 space-y-2">
          <div className="text-xs uppercase tracking-[0.2em] text-slate-400">iOS</div>
          <p className="text-sm text-slate-200">
            iOS-Installation erfolgt ueber TestFlight. Bitte den Link vom Betreiber anfordern.
          </p>
          <div className="text-[11px] text-slate-400">
            Erfordert Apple Developer Account und ein eingeladenes TestFlight-Build.
          </div>
        </div>

        <div className="text-xs text-slate-500">
          Fragen? Bitte den Betreiber kontaktieren.
        </div>
      </div>
    </div>
  );
};
