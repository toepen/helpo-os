import { Draggable } from "@hello-pangea/dnd";
import { Clock, MapPin, User } from "lucide-react";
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
  address?: string;
  items: OrderItem[];
  createdAt: string; // ISO String
  total: number; // In Cents
  pickup_time?: string;
}

export const OrderCard = ({ id, index, address, items, createdAt, total, pickup_time }: OrderProps) => {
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
                <CardTitle className="text-xl font-bold">#{id.slice(-4)}</CardTitle>
                <div className="flex items-center text-slate-500 text-xs mt-1">
                  <Clock className="w-3 h-3 mr-1" />
                  {formatDistanceToNow(new Date(createdAt), { addSuffix: true, locale: de })}
                </div>
              </div>
              <Badge variant="secondary" className="text-lg font-mono">
                {(total / 100).toFixed(2).replace(".", ",")} €
              </Badge>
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
            </CardContent>
          </Card>
        </div>
      )}
    </Draggable>
  );
};
