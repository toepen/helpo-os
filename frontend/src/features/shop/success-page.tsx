import { useEffect, useState } from "react";
import { useSearchParams, useParams } from "react-router-dom";
import { CheckCircle2, MessageCircle } from "lucide-react";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";

type OrderStatus = {
  order_id: string;
  status: string;
  payment_status: string;
};

export const SuccessPage = () => {
  const { tenantId = "" } = useParams();
  const [searchParams] = useSearchParams();
  const orderId = searchParams.get("order_id") || "";
  const [status, setStatus] = useState<OrderStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [waNumber, setWaNumber] = useState<string | null>(null);

  useEffect(() => {
    if (!orderId) return;
    api
      .get(`/api/shop/order/${orderId}`)
      .then((res) => setStatus(res.data))
      .catch(() => setError("Bestellung nicht gefunden."));
  }, [orderId]);

  useEffect(() => {
    if (!tenantId) return;
    api.get(`/api/shop/${tenantId}`).then((res) => setWaNumber(res.data?.whatsapp_number || null)).catch(() => {});
  }, [tenantId]);

  const waBase = waNumber ? `https://wa.me/${waNumber}` : "https://wa.me/";
  const waLink = orderId ? `${waBase}?text=${encodeURIComponent(`TRACK_ORDER:${orderId}`)}` : waBase;

  return (
    <div className="min-h-screen bg-[#f6f1ea] text-slate-900 flex items-center justify-center px-4">
      <div className="max-w-lg w-full bg-white rounded-3xl shadow-xl p-6 text-center">
        <CheckCircle2 className="w-12 h-12 text-emerald-500 mx-auto" />
        <h1 className="text-2xl font-semibold mt-4">Bezahlt! 🎉</h1>
        <p className="text-sm text-slate-500 mt-2">
          {status ? `Bestellnummer: ${status.order_id}` : "Deine Zahlung wurde bestätigt."}
        </p>
        {error ? <p className="text-sm text-rose-600 mt-3">{error}</p> : null}
        <Button className="mt-6 w-full" onClick={() => (window.location.href = waLink)}>
          <MessageCircle className="w-4 h-4 mr-2" />
          Zurück zum Chat
        </Button>
        <p className="text-[11px] text-slate-400 mt-3">
          Wir öffnen WhatsApp mit deiner Bestellnummer.
        </p>
      </div>
    </div>
  );
};
