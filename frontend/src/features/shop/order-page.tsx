import { useEffect, useMemo, useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";

import { publicApi } from "@/lib/public-api";
import { Button } from "@/components/ui/button";

type OrderItem = {
  name: string;
  quantity: number;
  price_cents?: number | null;
  customization?: string | null;
};

type OrderPayload = {
  order_code: string;
  status: string;
  payment_status: string;
  order_type?: string | null;
  total_cents: number;
  delivery_address?: string | null;
  can_change: boolean;
  can_cancel: boolean;
  delivery_tracking_url?: string | null;
  delivery_location?: { lat: number; lng: number } | null;
  driver_location?: { lat: number; lng: number; ts?: string } | null;
  items: OrderItem[];
};

const formatMoney = (cents: number) => `${(cents / 100).toFixed(2).replace(".", ",")} €`;

const formatStatus = (value?: string | null) => {
  if (!value) return "Unbekannt";
  return value.replaceAll("_", " ");
};

const toRad = (value: number) => (value * Math.PI) / 180;

const distanceKm = (a: { lat: number; lng: number }, b: { lat: number; lng: number }) => {
  const r = 6371;
  const dLat = toRad(b.lat - a.lat);
  const dLng = toRad(b.lng - a.lng);
  const lat1 = toRad(a.lat);
  const lat2 = toRad(b.lat);
  const x = Math.sin(dLat / 2) ** 2 + Math.sin(dLng / 2) ** 2 * Math.cos(lat1) * Math.cos(lat2);
  return 2 * r * Math.atan2(Math.sqrt(x), Math.sqrt(1 - x));
};

const estimateEtaMinutes = (
  driver: { lat: number; lng: number },
  dest: { lat: number; lng: number },
) => {
  const km = distanceKm(driver, dest);
  const kmh = 22;
  const minutes = Math.max(3, Math.round((km / kmh) * 60));
  return minutes;
};

export const OrderPage = () => {
  const { tenantId, orderCode } = useParams();
  const [searchParams] = useSearchParams();
  const phone = searchParams.get("phone") || "";
  const [payload, setPayload] = useState<OrderPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionLoading, setActionLoading] = useState(false);

  const endpoint = useMemo(() => {
    if (!tenantId || !orderCode) return null;
    const query = phone ? `?phone=${encodeURIComponent(phone)}` : "";
    return `/api/shop/${tenantId}/order/${orderCode}${query}`;
  }, [tenantId, orderCode, phone]);

  const refresh = async () => {
    if (!endpoint) return;
    try {
      const res = await publicApi.get(endpoint);
      setPayload(res.data as OrderPayload);
      setError(null);
    } catch (err) {
      setError("Bestellung konnte nicht geladen werden.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let active = true;
    let timer: number | undefined;
    const run = async () => {
      if (!active) return;
      await refresh();
      timer = window.setTimeout(run, 12000);
    };
    run();
    return () => {
      active = false;
      if (timer) window.clearTimeout(timer);
    };
  }, [endpoint]);

  const handleCancel = async () => {
    if (!tenantId || !orderCode) return;
    setActionError(null);
    setActionLoading(true);
    try {
      const query = phone ? `?phone=${encodeURIComponent(phone)}` : "";
      await publicApi.post(`/api/shop/${tenantId}/order/${orderCode}/cancel${query}`);
      await refresh();
    } catch (err) {
      setActionError("Stornierung nicht möglich.");
    } finally {
      setActionLoading(false);
    }
  };

  const handleChange = async () => {
    if (!tenantId || !orderCode) return;
    setActionError(null);
    setActionLoading(true);
    try {
      const query = phone ? `?phone=${encodeURIComponent(phone)}` : "";
      const res = await publicApi.post(`/api/shop/${tenantId}/order/${orderCode}/change-link${query}`);
      const link = res.data?.link as string | undefined;
      if (link) {
        window.location.assign(link);
      } else {
        setActionError("Aenderungslink konnte nicht erstellt werden.");
      }
    } catch (err) {
      setActionError("Aenderung nicht moeglich.");
    } finally {
      setActionLoading(false);
    }
  };

  if (!tenantId || !orderCode) {
    return (
      <div className="min-h-screen bg-slate-950 text-white flex items-center justify-center p-6">
        <div className="text-center text-sm text-slate-300">Bestelllink ungueltig.</div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-950 text-white flex flex-col">
      <div className="p-6 border-b border-white/10">
        <p className="text-xs uppercase tracking-[0.3em] text-slate-400">Bestelluebersicht</p>
        <h1 className="text-2xl font-semibold tracking-tight">
          Bestellung {orderCode.toUpperCase()}
        </h1>
      </div>

      <div className="flex-1 p-6 space-y-6">
        {loading ? <div className="text-sm text-slate-400">Lade Bestellung…</div> : null}
        {error ? <div className="text-sm text-rose-300">{error}</div> : null}

        {payload ? (
          <>
            <div className="rounded-2xl border border-white/10 bg-white/5 p-4 space-y-2">
              <div className="text-xs uppercase tracking-[0.2em] text-slate-400">Status</div>
              <div className="text-lg font-semibold">{formatStatus(payload.status)}</div>
              <div className="text-sm text-slate-400">
                Zahlung: {formatStatus(payload.payment_status)}
              </div>
            </div>

            <div className="rounded-2xl border border-white/10 bg-white/5 p-4 space-y-2">
              <div className="text-xs uppercase tracking-[0.2em] text-slate-400">Artikel</div>
              <div className="space-y-2 text-sm text-slate-100">
                {payload.items.map((item, idx) => (
                  <div key={idx} className="flex justify-between">
                    <div>
                      {item.quantity}x {item.name}
                      {item.customization ? (
                        <div className="text-xs text-slate-400">{item.customization}</div>
                      ) : null}
                    </div>
                    <div className="text-slate-300">
                      {item.price_cents ? formatMoney(item.price_cents * item.quantity) : ""}
                    </div>
                  </div>
                ))}
              </div>
              <div className="flex justify-between border-t border-white/10 pt-3 text-sm">
                <span className="text-slate-400">Gesamt</span>
                <span className="font-semibold">{formatMoney(payload.total_cents)}</span>
              </div>
            </div>

            {payload.delivery_address ? (
              <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
                <div className="text-xs uppercase tracking-[0.2em] text-slate-400">Lieferadresse</div>
                <div className="mt-2 text-sm text-slate-100">{payload.delivery_address}</div>
              </div>
            ) : null}

            <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
              <div className="text-xs uppercase tracking-[0.2em] text-slate-400">Tracking</div>
              {payload.driver_location?.lat ? (
                <div className="mt-2 text-sm text-slate-100">
                  {payload.delivery_location ? (
                    <div className="text-slate-200">
                      ETA: ca. {estimateEtaMinutes(payload.driver_location, payload.delivery_location)} Min.
                    </div>
                  ) : null}
                  <div className="text-slate-200">
                    Letzter Standort: {payload.driver_location.lat.toFixed(4)},{" "}
                    {payload.driver_location.lng.toFixed(4)}
                  </div>
                </div>
              ) : (
                <div className="mt-2 text-sm text-slate-400">Noch kein Live-Standort.</div>
              )}
              {payload.driver_location?.lat ? (
                <div className="mt-3 rounded-xl overflow-hidden border border-white/10">
                  <div className="bg-white/5 px-2 py-1 text-[10px] uppercase tracking-wide text-emerald-300">
                    Live Position
                  </div>
                  <iframe
                    title="Live Map"
                    src={`https://www.openstreetmap.org/export/embed.html?bbox=${
                      payload.driver_location.lng - 0.0035
                    },${payload.driver_location.lat - 0.0035},${
                      payload.driver_location.lng + 0.0035
                    },${payload.driver_location.lat + 0.0035}&layer=mapnik&marker=${
                      payload.driver_location.lat
                    },${payload.driver_location.lng}`}
                    className="h-36 w-full border-0"
                    loading="lazy"
                  />
                </div>
              ) : null}
              {payload.delivery_tracking_url ? (
                <Button
                  asChild
                  variant="outline"
                  className="mt-3 border-white/20 text-white hover:bg-white/10"
                >
                  <a href={payload.delivery_tracking_url} target="_blank" rel="noreferrer">
                    Live-Tracking oeffnen
                  </a>
                </Button>
              ) : null}
            </div>

            <div className="rounded-2xl border border-white/10 bg-white/5 p-4 space-y-3">
              <div className="text-xs uppercase tracking-[0.2em] text-slate-400">Aktionen</div>
              {actionError ? <div className="text-xs text-rose-300">{actionError}</div> : null}
              <div className="grid grid-cols-2 gap-3">
                <Button
                  variant="secondary"
                  onClick={handleChange}
                  disabled={!payload.can_change || actionLoading}
                >
                  Aendern
                </Button>
                <Button
                  variant="destructive"
                  onClick={handleCancel}
                  disabled={!payload.can_cancel || actionLoading}
                >
                  Stornieren
                </Button>
              </div>
            </div>
          </>
        ) : null}
      </div>
    </div>
  );
};
