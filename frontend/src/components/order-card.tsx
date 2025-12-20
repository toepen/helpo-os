import { Draggable } from "@hello-pangea/dnd";
import { ArrowRightCircle, Clock, MapPin, User } from "lucide-react";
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
  status?: string;
  onAdvance?: () => void;
  onToggleHistory?: () => void;
  historyOpen?: boolean;
  historyItems?: { role: string; content: string; created_at?: string }[];
  historyLoading?: boolean;
}

export const OrderCard = ({
  id,
  index,
  address,
  items,
  createdAt,
  total,
  pickup_time,
  order_type,
  onPickupTimeSave,
  payment_status,
  customerName,
  onAdvance,
  onToggleHistory,
  historyOpen,
  historyItems,
  historyLoading,
}: OrderProps) => {
  const paymentBadge =
    payment_status === "PAID"
      ? "bg-green-100 text-green-800 border-green-200"
      : payment_status === "FAILED"
        ? "bg-red-100 text-red-700 border-red-200"
        : payment_status === "REFUNDED" || payment_status === "REFUNDED_PARTIAL"
          ? "bg-amber-100 text-amber-800 border-amber-200"
          : payment_status === "DISPUTED" || payment_status === "ON_HOLD"
            ? "bg-yellow-100 text-yellow-800 border-yellow-200"
            : "bg-slate-100 text-slate-700 border-slate-200";

  return (
    <Draggable draggableId={id} index={index}>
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
              "border-2 shadow-sm touch-manipulation transition-colors",
              snapshot.isDragging ? "border-blue-500 shadow-xl rotate-2" : "border-slate-200",
            )}
          >
            <CardHeader className="p-4 pb-2 flex flex-row justify-between items-start space-y-0">
              <div className="flex flex-col">
                <CardTitle className="text-lg font-bold">
                  {customerName || "Gast"}
                </CardTitle>
                <span className="text-[11px] text-slate-500">#{id.slice(-6)}</span>
                <div className="flex items-center text-slate-500 text-xs mt-1">
                  <Clock className="w-3 h-3 mr-1" />
                  {formatDistanceToNow(new Date(createdAt), { addSuffix: true, locale: de })}
                </div>
              </div>
              <div className="flex flex-col items-end gap-1">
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
                ) : null}
                <Badge variant="secondary" className="text-lg font-mono">
                  {(total / 100).toFixed(2).replace(".", ",")} €
                </Badge>
                {payment_status && (
                  <Badge variant="outline" className={cn("text-[11px] border", paymentBadge)}>
                    {payment_status}
                  </Badge>
                )}
              </div>
            </CardHeader>

            <CardContent className="p-4 pt-2">
              {/* Items List */}
              <ul className="space-y-3 mb-4">
                {items.map((item, idx) => (
                  <li
                    key={idx}
                    className="flex justify-between items-start border-b border-slate-100 pb-1 last:border-0"
                  >
                    <span className="font-bold text-lg">
                      {item.quantity}x {item.name}
                    </span>
                    {item.notes && (
                      <span className="text-red-500 text-xs font-bold bg-red-50 px-1 rounded block mt-1">
                        ⚠️ {item.notes}
                      </span>
                    )}
                  </li>
                ))}
              </ul>

              {/* Delivery / Pickup Info */}
              {address ? (
                <div className="bg-slate-100 p-2 rounded-md flex items-start text-sm">
                  <MapPin className="w-4 h-4 mr-2 mt-0.5 text-blue-600 shrink-0" />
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
                    className="text-blue-600 hover:underline font-semibold"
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
