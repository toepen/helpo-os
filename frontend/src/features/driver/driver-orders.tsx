import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { MapPin, PhoneCall, Truck, Wallet } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { driverApi } from "@/lib/driver-api";
import { startDriverTracking } from "@/lib/driver-location";

type DriverOrder = {
  id: string;
  order_code?: string | null;
  delivery_status?: string | null;
  total_cents: number;
  payment_method?: string | null;
  payment_status?: string | null;
  address?: string | null;
  customer_phone?: string | null;
  items?: { name: string; quantity: number }[];
};

type DriverPayload = {
  orders: DriverOrder[];
  driver: { name: string; cash_in_hand: number };
};

const formatMoney = (cents: number) => (cents / 100).toFixed(2).replace(".", ",");

export const DriverOrdersPage = () => {
  const navigate = useNavigate();
  const [payload, setPayload] = useState<DriverPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [trackingEnabled, setTrackingEnabled] = useState(false);
  const [trackingError, setTrackingError] = useState<string | null>(null);
  const trackerRef = useRef<{ stop: () => void } | null>(null);

  const fetchOrders = async () => {
    try {
      const res = await driverApi.get("/api/driver/orders");
      setPayload(res.data as DriverPayload);
    } catch (err) {
      console.error("Driver orders failed", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!window.localStorage.getItem("driverToken")) {
      navigate("/driver/login");
      return;
    }
    fetchOrders();
    const interval = window.setInterval(fetchOrders, 15000);
    return () => window.clearInterval(interval);
  }, [navigate]);

  const orders = payload?.orders || [];
  const activeOrderId = orders[0]?.id;

  useEffect(() => {
    if (!trackingEnabled) {
      trackerRef.current?.stop();
      trackerRef.current = null;
      return;
    }
    if (!activeOrderId) {
      setTrackingError("Keine aktive Lieferung gefunden.");
      return;
    }

    setTrackingError(null);
    let active = true;
    startDriverTracking(
      async (payload) => {
        if (!active) return;
        try {
          await driverApi.post("/api/driver/location", {
            lat: payload.lat,
            lng: payload.lng,
            order_id: activeOrderId,
          });
        } catch (err) {
          console.error("Driver location update failed", err);
        }
      },
      (message) => {
        if (!active) return;
        setTrackingError(message);
      },
    ).then((tracker) => {
      if (!active) {
        tracker.stop();
        return;
      }
      trackerRef.current = tracker;
    });

    return () => {
      active = false;
      trackerRef.current?.stop();
      trackerRef.current = null;
    };
  }, [trackingEnabled, activeOrderId]);

  const handleStatusUpdate = async (order: DriverOrder, status: "PICKED_UP" | "DELIVERED") => {
    try {
      await driverApi.post(`/api/driver/orders/${order.id}/status`, { status });
      if (status === "DELIVERED") {
        const isCash = (order.payment_method || "").toLowerCase() === "cash" ||
          (order.payment_method || "").toLowerCase() === "bar" ||
          (order.payment_method || "").toLowerCase() === "barzahlung";
        if (isCash) {
          window.alert(`⚠️ BAR einsammeln: €${formatMoney(order.total_cents)}`);
        }
      }
      fetchOrders();
    } catch (err) {
      console.error("Failed to update status", err);
    }
  };

  const handleLogout = () => {
    window.localStorage.removeItem("driverToken");
    navigate("/driver/login");
  };

  return (
    <div className="min-h-screen bg-slate-50 p-4">
      <div className="flex items-center justify-between mb-4">
        <div>
          <h1 className="text-xl font-black">Meine Lieferungen</h1>
          <p className="text-sm text-slate-500">{payload?.driver?.name || "Fahrer"}</p>
        </div>
        <Button variant="outline" onClick={handleLogout}>
          Abmelden
        </Button>
      </div>

      <Card className="mb-4">
        <CardContent className="flex items-center gap-3 py-3">
          <Wallet className="h-5 w-5 text-emerald-600" />
          <div>
            <p className="text-xs uppercase text-slate-400">Cash in der Tasche</p>
            <p className="text-lg font-bold">€ {formatMoney(payload?.driver?.cash_in_hand || 0)}</p>
          </div>
        </CardContent>
      </Card>

      <Card className="mb-4">
        <CardContent className="flex items-center justify-between gap-3 py-3">
          <div>
            <p className="text-xs uppercase text-slate-400">Live Standort</p>
            <p className="text-sm text-slate-600">
              {trackingEnabled ? "Wird geteilt" : "Ausgeschaltet"}
            </p>
            {trackingError ? (
              <p className="text-xs text-rose-500 mt-1">{trackingError}</p>
            ) : null}
          </div>
          <Button
            variant={trackingEnabled ? "secondary" : "default"}
            onClick={() => setTrackingEnabled((prev) => !prev)}
            disabled={orders.length === 0}
          >
            {trackingEnabled ? "Stoppen" : "Starten"}
          </Button>
        </CardContent>
      </Card>

      {loading ? <p className="text-sm text-slate-500">Lade...</p> : null}

      {orders.length === 0 && !loading ? (
        <p className="text-sm text-slate-500">Keine Lieferungen zugewiesen.</p>
      ) : null}

      <div className="space-y-4">
        {orders.map((order) => {
          const status = (order.delivery_status || "ASSIGNED").toUpperCase();
          const nextAction = status === "PICKED_UP" ? "DELIVERED" : "PICKED_UP";
          const isCash = (order.payment_method || "").toLowerCase() === "cash" ||
            (order.payment_method || "").toLowerCase() === "bar" ||
            (order.payment_method || "").toLowerCase() === "barzahlung";

          return (
            <Card key={order.id} className="border border-slate-200">
              <CardHeader className="pb-2">
                <CardTitle className="flex items-center justify-between text-base">
                  <span>Bestellung {order.order_code || order.id.slice(-6)}</span>
                  <span className={isCash ? "text-rose-600" : "text-emerald-600"}>
                    {isCash ? `€${formatMoney(order.total_cents)} BAR` : "Bezahlt"}
                  </span>
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="text-sm text-slate-700 flex items-start gap-2">
                  <MapPin className="h-4 w-4 text-[color:var(--accent-600)] mt-0.5" />
                  <span>{order.address || "Adresse fehlt"}</span>
                </div>
                {order.items?.length ? (
                  <div className="text-xs text-slate-600 space-y-1">
                    {order.items.map((item, idx) => (
                      <div key={idx}>
                        {item.quantity}x {item.name}
                      </div>
                    ))}
                  </div>
                ) : null}
                <div className="grid grid-cols-2 gap-2">
                  <Button
                    variant="outline"
                    onClick={() =>
                      window.location.assign(
                        `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(order.address || "")}`,
                      )
                    }
                  >
                    <MapPin className="h-4 w-4 mr-1" />
                    Navigation
                  </Button>
                  <Button
                    variant="outline"
                    onClick={() => window.location.assign(`tel:${order.customer_phone || ""}`)}
                  >
                    <PhoneCall className="h-4 w-4 mr-1" />
                    Anrufen
                  </Button>
                </div>
                <Button
                  className="w-full"
                  onClick={() => handleStatusUpdate(order, nextAction as "PICKED_UP" | "DELIVERED")}
                >
                  <Truck className="h-4 w-4 mr-2" />
                  {nextAction === "PICKED_UP" ? "Abgeholt" : "Geliefert"}
                </Button>
              </CardContent>
            </Card>
          );
        })}
      </div>
    </div>
  );
};
