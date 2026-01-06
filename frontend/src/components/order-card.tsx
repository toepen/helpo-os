import { useState } from "react";
import { Draggable } from "@hello-pangea/dnd";
import {
  AlertTriangle,
  ArrowRightCircle,
  CheckCircle2,
  Clock,
  CreditCard,
  ExternalLink,
  GripVertical,
  Loader2,
  Lock,
  MapPin,
  Printer,
  Truck,
  User,
} from "lucide-react";
import { formatDistanceToNow } from "date-fns";
import { de } from "date-fns/locale";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";

interface OrderItem {
  name: string;
  quantity: number;
  notes?: string;
}

interface OrderProps {
  id: string;
  order_code?: string | null;
  index: number;
  customerHash: string; // e.g. "User-4829"
  customerName?: string;
  address?: string;
  items: OrderItem[];
  createdAt: string; // ISO String
  total: number; // In Cents
  pickup_time?: string;
  order_type?: string;
  phone?: string;
  onPickupTimeSave?: (time: string) => void;
  payment_status?: string;
  payment_method?: string;
  status?: string;
  delivery_provider?: string;
  delivery_tracking_url?: string | null;
  delivery_status?: string | null;
  driver_id?: string | null;
  driver_location?: { lat: number; lng: number; ts?: string } | null;
  onAdvance?: () => void;
  dragDisabled?: boolean;
  onRequestDriver?: () => void;
  driverLoading?: boolean;
  driverEnabled?: boolean;
  drivers?: { id: string; name: string }[];
  assignedDriverId?: string | null;
  onAssignDriver?: (driverId: string) => void;
  onToggleHistory?: () => void;
  historyOpen?: boolean;
  historyItems?: { role: string; content: string; created_at?: string }[];
  historyLoading?: boolean;
  canPrint?: boolean;
  onPrint?: () => void;
  isPrinted?: boolean;
  printedAtLabel?: string;
}

export const OrderCard = ({
  id,
  order_code,
  index,
  address,
  items,
  createdAt,
  total,
  pickup_time,
  order_type,
  onPickupTimeSave,
  payment_status,
  payment_method,
  customerName,
  onAdvance,
  delivery_tracking_url,
  delivery_status,
  driver_id,
  driver_location,
  onRequestDriver,
  driverLoading,
  driverEnabled,
  drivers = [],
  assignedDriverId,
  onAssignDriver,
  onToggleHistory,
  historyOpen,
  historyItems,
  historyLoading,
  dragDisabled,
  canPrint,
  onPrint,
  isPrinted,
  printedAtLabel,
}: OrderProps) => {
  const [expanded, setExpanded] = useState(false);
  const itemPreview = items.slice(0, 2);
  const hasMoreItems = items.length > itemPreview.length;
  const isPaid = payment_status === "PAID";
  const paymentLabel = isPaid ? "Bezahlt" : "Unbezahlt";
  const orderTypeLabel = order_type === "DELIVERY" ? "Lieferung" : "Abholung";
  const paymentMethodLabel = payment_method
    ? {
        CASH: "Bar",
        STRIPE: "Karte",
        PAYPAL: "PayPal",
        CARD_AT_DOOR: "Karte vor Ort",
      }[payment_method] || payment_method.replace(/_/g, " ")
    : null;
  const trackingActive =
    !!delivery_tracking_url &&
    !!delivery_status &&
    ["ASSIGNED", "PICKED_UP"].includes(delivery_status);
  const mapSrc =
    trackingActive && driver_location
      ? (() => {
          const lat = driver_location.lat;
          const lng = driver_location.lng;
          const pad = 0.0035;
          const bbox = `${lng - pad},${lat - pad},${lng + pad},${lat + pad}`;
          return `https://www.openstreetmap.org/export/embed.html?bbox=${bbox}&layer=mapnik&marker=${lat},${lng}`;
        })()
      : null;

  return (
    <Draggable draggableId={id} index={index} isDragDisabled={!!dragDisabled}>
      {(provided, snapshot) => (
        <div
          ref={provided.innerRef}
          {...provided.draggableProps}
          {...provided.dragHandleProps}
          className="mb-4"
          style={{ ...provided.draggableProps.style }}
        >
          <Card
            className={cn(
              "border-2 shadow-sm touch-manipulation transition-colors cursor-grab active:cursor-grabbing hover:border-[color:var(--accent-300)]",
              snapshot.isDragging
                ? "border-[color:var(--accent-500)] shadow-xl rotate-2"
                : "border-slate-200",
            )}
          >
            <CardHeader className="p-4 pb-2 flex flex-row justify-between items-start space-y-0">
              <div className="flex flex-col">
                <div className="flex items-center gap-2">
                  <GripVertical className="h-4 w-4 text-slate-300" />
                  <CardTitle className="text-lg font-bold">
                    {customerName || "Gast"}
                  </CardTitle>
                </div>
                <span className="text-[11px] text-slate-500">#{order_code || id.slice(-6)}</span>
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-700">
                    {order_type === "DELIVERY" ? <Truck className="h-3 w-3" /> : <User className="h-3 w-3" />}
                    {orderTypeLabel}
                  </span>
                  <span
                    className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                      isPaid
                        ? "bg-emerald-100 text-emerald-700"
                        : "bg-amber-100 text-amber-700"
                    }`}
                  >
                    {isPaid ? <CheckCircle2 className="h-3 w-3" /> : <AlertTriangle className="h-3 w-3" />}
                    {paymentLabel}
                  </span>
                  {paymentMethodLabel ? (
                    <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-700">
                      <CreditCard className="h-3 w-3" />
                      {paymentMethodLabel}
                    </span>
                  ) : null}
                </div>
                <div className="flex items-center text-slate-500 text-xs mt-1">
                  <Clock className="w-3 h-3 mr-1" />
                  {formatDistanceToNow(new Date(createdAt), { addSuffix: true, locale: de })}
                </div>
              </div>
              <div className="flex flex-col items-end gap-1">
                {trackingActive ? (
                  <Badge className="bg-emerald-100 text-emerald-700 border border-emerald-200 text-[10px] uppercase tracking-wide">
                    Live
                  </Badge>
                ) : null}
                {onAdvance ? (
                  <button
                    type="button"
                    className="text-slate-500 hover:text-slate-900 transition"
                    onClick={(e) => {
                      e.stopPropagation();
                      onAdvance();
                    }}
                    title="Zum nächsten Status"
                    aria-label="Zum nächsten Status"
                  >
                    <ArrowRightCircle className="w-5 h-5" />
                  </button>
                ) : dragDisabled ? (
                  <span className="text-slate-400" title="Statusänderung deaktiviert" aria-label="Statusänderung deaktiviert">
                    <Lock className="w-5 h-5" />
                  </span>
                ) : null}
                {canPrint && onPrint ? (
                  <button
                    type="button"
                    className="inline-flex items-center gap-1 rounded-full border border-slate-200 px-2 py-1 text-[10px] font-semibold text-slate-600 hover:text-slate-900"
                    onClick={(e) => {
                      e.stopPropagation();
                      onPrint();
                    }}
                    title={isPrinted ? "Bon erneut drucken" : "Bon drucken"}
                    aria-label={isPrinted ? "Bon erneut drucken" : "Bon drucken"}
                  >
                    <Printer className="w-4 h-4" />
                    {isPrinted ? "Reprint" : "Drucken"}
                  </button>
                ) : null}
                {isPrinted ? (
                  <Badge className="bg-slate-100 text-slate-600 border border-slate-200 text-[10px] uppercase tracking-wide">
                    Gedruckt{printedAtLabel ? ` · ${printedAtLabel}` : ""}
                  </Badge>
                ) : null}
                {delivery_tracking_url ? (
                  <a
                    href={delivery_tracking_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-[11px] font-semibold text-[color:var(--accent-600)] hover:text-[color:var(--accent-700)]"
                  >
                    <ExternalLink className="h-3 w-3" />
                    Tracking öffnen
                  </a>
                ) : onRequestDriver && !assignedDriverId ? (
                  <button
                    type="button"
                    className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-white px-2 py-1 text-[11px] font-semibold text-slate-700 hover:text-slate-900"
                    onClick={(e) => {
                      e.stopPropagation();
                      if (driverEnabled === false || driverLoading) return;
                      onRequestDriver();
                    }}
                    title={driverEnabled === false ? "Bitte Anbieter in den Einstellungen verbinden." : "Fahrer rufen"}
                    aria-label="Fahrer rufen"
                  >
                    {driverLoading ? <Loader2 className="h-3 w-3 animate-spin" /> : <Truck className="h-3 w-3" />}
                    Fahrer rufen
                  </button>
                ) : null}
                {onRequestDriver && driverEnabled === false ? (
                  <a href="/dashboard/settings" className="text-[10px] text-slate-500 hover:text-slate-700">
                    Anbieter verbinden
                  </a>
                ) : null}
                <Badge variant="secondary" className="text-base font-semibold">
                  {(total / 100).toFixed(2).replace(".", ",")} €
                </Badge>
                {payment_method ? (
                  <Badge variant="outline" className="text-[11px] border border-slate-200 text-slate-600">
                    {payment_method}
                  </Badge>
                ) : null}
              </div>
            </CardHeader>

            <CardContent className="p-4 pt-2">
              {/* Items List */}
              <ul className="space-y-2 mb-3">
                {(expanded ? items : itemPreview).map((item, idx) => (
                  <li
                    key={idx}
                    className="flex justify-between items-start border-b border-slate-100 pb-1 last:border-0"
                  >
                    <span className="font-semibold text-sm">
                      {item.quantity}x {item.name}
                    </span>
                    {item.notes && (
                      <span className="text-red-500 text-[10px] font-semibold bg-red-50 px-1 rounded block mt-1">
                        ⚠️ {item.notes}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
              {hasMoreItems ? (
                <button
                  type="button"
                  className="text-xs font-semibold text-[color:var(--accent-600)] hover:text-[color:var(--accent-700)]"
                  onClick={(e) => {
                    e.stopPropagation();
                    setExpanded((prev) => !prev);
                  }}
                >
                  {expanded ? "Weniger anzeigen" : `+${items.length - itemPreview.length} weitere anzeigen`}
                </button>
              ) : null}

              {/* Delivery / Pickup Info */}
              {address ? (
                <div className="bg-slate-100 p-2 rounded-md flex items-start text-sm">
                  <MapPin className="w-4 h-4 mr-2 mt-0.5 text-[color:var(--accent-600)] shrink-0" />
                  <span className="font-medium text-slate-900 break-words leading-tight">{address}</span>
                </div>
              ) : (
                <div className="bg-green-100 p-2 rounded-md flex items-center text-sm text-green-800">
                  <User className="w-4 h-4 mr-2" />
                  <span className="font-bold">
                    Abholung / Pickup{pickup_time ? ` · ${pickup_time}` : ""}
                  </span>
                </div>
              )}
              {address && onAssignDriver ? (
                <div className="mt-3">
                  <label className="text-[11px] uppercase tracking-wide text-slate-400">Fahrer zuweisen</label>
                  {drivers.length ? (
                    <select
                      className="mt-1 w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm focus:border-slate-400 focus:outline-none"
                      value={assignedDriverId || ""}
                      onChange={(e) => {
                        if (!e.target.value) return;
                        onAssignDriver(e.target.value);
                      }}
                    >
                      <option value="">Auswählen…</option>
                      {drivers.map((driver) => (
                        <option key={driver.id} value={driver.id}>
                          {driver.name}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <p className="text-xs text-slate-500 mt-1">Keine Fahrer angelegt.</p>
                  )}
                </div>
              ) : null}
              {delivery_status ? (
                <div className="mt-2 text-[11px] uppercase tracking-wide text-slate-400">
                  Fahrerstatus: {delivery_status}
                </div>
              ) : null}
              {mapSrc ? (
                <div className="mt-3 rounded-xl overflow-hidden border border-slate-200">
                  <div className="bg-slate-50 px-2 py-1 text-[10px] uppercase tracking-wide text-emerald-600">
                    Live Position
                  </div>
                  <iframe
                    title="Live Map"
                    src={mapSrc}
                    className="h-36 w-full border-0"
                    loading="lazy"
                  />
                </div>
              ) : null}

              {/* Inline pickup time setter */}
              {!address && order_type === "PICKUP" && onPickupTimeSave ? (
                <div className="mt-3 flex items-center gap-2 text-xs">
                  <label className="text-slate-500 font-semibold">Abholzeit:</label>
                  <input
                    type="time"
                    defaultValue={pickup_time}
                    className="border rounded px-2 py-1 text-xs"
                    onBlur={(e) => e.target.value && onPickupTimeSave(e.target.value)}
                  />
                </div>
              ) : null}

              {/* History Toggle */}
              {onToggleHistory ? (
                <div className="mt-3 text-xs">
                  <button
                    className="text-[color:var(--accent-600)] hover:underline font-semibold"
                    onClick={onToggleHistory}
                  >
                    {historyOpen ? "Chat verstecken" : "Chat anzeigen"}
                  </button>
                  {historyOpen ? (
                    <div className="mt-2 max-h-40 overflow-y-auto border rounded p-2 bg-slate-50 space-y-1 text-[11px]">
                      {historyLoading ? (
                        <span className="text-slate-500">Lade...</span>
                      ) : historyItems && historyItems.length ? (
                        historyItems.map((m, idx) => (
                          <div key={idx} className="flex gap-1">
                            <span className="font-bold">{m.role === "human" ? "Gast:" : "Bot:"}</span>
                            <span className="text-slate-700">{m.content}</span>
                          </div>
                        ))
                      ) : (
                        <span className="text-slate-500">Keine Einträge.</span>
                      )}
                    </div>
                  ) : null}
                </div>
              ) : null}
            </CardContent>
          </Card>
        </div>
      )}
    </Draggable>
  );
};
