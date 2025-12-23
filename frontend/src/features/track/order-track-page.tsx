import { useEffect, useMemo, useState } from "react";
import { useParams } from "react-router-dom";

import { publicApi } from "@/lib/public-api";
import { Button } from "@/components/ui/button";

type TrackPayload = {
  order_code: string;
  status: string | null;
  delivery_status: string | null;
  payment_status: string | null;
  driver_location?: {
    lat: number;
    lng: number;
    ts?: string;
  } | null;
  delivery_location?: {
    lat: number;
    lng: number;
  } | null;
  map_url?: string | null;
  delivery_tracking_url?: string | null;
};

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

export const OrderTrackPage = () => {
  const { tenantId, orderCode } = useParams();
  const [payload, setPayload] = useState<TrackPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const endpoint = useMemo(() => {
    if (!tenantId || !orderCode) return null;
    return `/api/shop/${tenantId}/track/${orderCode}`;
  }, [tenantId, orderCode]);

  useEffect(() => {
    if (!endpoint) return;
    let active = true;
    let timer: number | undefined;
    const fetchData = async () => {
      try {
        const res = await publicApi.get(endpoint);
        if (!active) return;
        setPayload(res.data as TrackPayload);
        setError(null);
      } catch (err) {
        if (!active) return;
        setError("Tracking nicht verfügbar.");
      } finally {
        if (active) setLoading(false);
      }
      timer = window.setTimeout(fetchData, 10000);
    };
    fetchData();
    return () => {
      active = false;
      if (timer) window.clearTimeout(timer);
    };
  }, [endpoint]);

  if (!tenantId || !orderCode) {
    return (
      <div className="min-h-screen bg-slate-950 text-white flex items-center justify-center p-6">
        <div className="text-center text-sm text-slate-300">Tracking-Link ist ungueltig.</div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-950 text-white flex flex-col">
      <div className="p-6 border-b border-white/10">
        <p className="text-xs uppercase tracking-[0.3em] text-slate-400">Live Tracking</p>
        <h1 className="text-2xl font-semibold tracking-tight">Bestellung {orderCode.toUpperCase()}</h1>
      </div>

      <div className="flex-1 p-6 space-y-6">
        {loading ? (
          <div className="text-sm text-slate-400">Tracking wird geladen…</div>
        ) : error ? (
          <div className="text-sm text-rose-300">{error}</div>
        ) : (
          <>
            <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
              <div className="text-xs uppercase tracking-[0.2em] text-slate-400">Status</div>
              <div className="mt-2 text-lg font-semibold">{formatStatus(payload?.status)}</div>
              <div className="mt-1 text-sm text-slate-400">
                Lieferung: {formatStatus(payload?.delivery_status)}
              </div>
            </div>

            <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
              <div className="flex items-center justify-between text-xs uppercase tracking-[0.2em] text-slate-400">
                <span>Fahrer</span>
                {payload?.driver_location?.lat ? (
                  <span className="rounded-full border border-emerald-200 bg-emerald-100 px-2 py-0.5 text-[10px] text-emerald-700">
                    Live
                  </span>
                ) : null}
              </div>
              {payload?.driver_location?.lat ? (
                <>
                  {payload.delivery_location ? (
                    <div className="mt-2 text-sm text-slate-200">
                      ETA: ca. {estimateEtaMinutes(payload.driver_location, payload.delivery_location)} Min.
                    </div>
                  ) : null}
                  <div className="mt-2 text-sm text-slate-200">
                    Letzter Standort: {payload.driver_location.lat.toFixed(4)},{" "}
                    {payload.driver_location.lng.toFixed(4)}
                  </div>
                  {payload.map_url ? (
                    <Button
                      asChild
                      variant="outline"
                      className="mt-3 border-white/20 text-white hover:bg-white/10"
                    >
                      <a href={payload.map_url} target="_blank" rel="noreferrer">
                        Standort auf Karte
                      </a>
                    </Button>
                  ) : null}
                </>
              ) : (
                <div className="mt-2 text-sm text-slate-400">Noch kein Live-Standort.</div>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
};
