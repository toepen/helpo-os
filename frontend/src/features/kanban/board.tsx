import { useEffect, useState } from "react";
import { DragDropContext, Droppable, DropResult } from "@hello-pangea/dnd";

import { OrderCard } from "@/components/order-card";
import { api } from "@/lib/api";
import { OrderCardData } from "@/features/orders/types";
import { format } from "date-fns";

// Column Definitions
const COLUMNS = {
  NEW: { id: "NEW", title: "🔔 Neu", color: "bg-red-50" },
  COOKING: { id: "COOKING", title: "🔥 In Zubereitung", color: "bg-orange-50" },
  READY: { id: "READY", title: "✅ Bereit / Fahrer", color: "bg-green-50" },
  ON_HOLD: { id: "ON_HOLD", title: "⏸️ On Hold", color: "bg-yellow-50" },
} as const;

type ColumnKey = keyof typeof COLUMNS;
type AllColumnKey = ColumnKey | "DONE";

const STATUS_FLOW: Record<string, AllColumnKey | null> = {
  NEW: "COOKING",
  COOKING: "READY",
  READY: "DONE",
  DONE: null,
  ON_HOLD: "COOKING",
};

type Order = OrderCardData;

// Basic state mover used for optimistic UI
const moveOrder = (
  state: Record<AllColumnKey, Order[]>,
  from: AllColumnKey,
  to: AllColumnKey,
  sourceIdx: number,
  destIdx: number,
) => {
  const newState: Record<AllColumnKey, Order[]> = {
    NEW: [...state.NEW],
    COOKING: [...state.COOKING],
    READY: [...state.READY],
    DONE: [...state.DONE],
    ON_HOLD: [...state.ON_HOLD],
  };
  const [moved] = newState[from].splice(sourceIdx, 1);
  newState[to].splice(destIdx, 0, moved);
  return newState;
};

export const KanbanBoard = () => {
  const [orders, setOrders] = useState<Record<AllColumnKey, Order[]>>({
    NEW: [],
    COOKING: [],
    READY: [],
    DONE: [],
    ON_HOLD: [],
  });
  const [openHistoryId, setOpenHistoryId] = useState<string | null>(null);
  const [history, setHistory] = useState<Record<string, any[]>>({});
  const [historyLoading, setHistoryLoading] = useState<Record<string, boolean>>({});

  useEffect(() => {
    const fetchOrders = async () => {
      try {
        const res = await api.get("/api/orders");
        const data = (res.data as any[]) || [];
        const mapped: Record<AllColumnKey, Order[]> = { NEW: [], COOKING: [], READY: [], DONE: [], ON_HOLD: [] };
        data.forEach((o: any) => {
          const status = (o.status as AllColumnKey) || "NEW";
          const target = mapped[status] ? status : "NEW";
          mapped[target].push({
            id: o.id,
            customerHash: o.customer_name || o.id,
            customerName: o.customer_name || undefined,
            phone: o.customer_phone_id,
            address:
              o.order_type === "DELIVERY"
                ? o.delivery_address_json?.formatted || o.delivery_address_json?.street
                : undefined,
            items: o.items || [],
            createdAt: o.created_at || o.createdAt || new Date().toISOString(),
            total: o.total_cents || o.total || 0,
            pickup_time: o.requested_pickup_time
              ? format(new Date(o.requested_pickup_time), "HH:mm")
              : undefined,
            order_type: o.order_type,
            status: o.status,
            payment_status: o.payment_status,
          });
        });
        setOrders(mapped);
      } catch (err) {
        console.error("Failed to load orders", err);
      }
    };
    fetchOrders();
  }, []);

  // Handle Drag End
  const onDragEnd = async (result: DropResult) => {
    const { source, destination, draggableId } = result;

    if (!destination) return;
    if (source.droppableId === destination.droppableId && source.index === destination.index) return;

    const startCol = source.droppableId as AllColumnKey;
    const endCol = destination.droppableId as AllColumnKey;

    // Block drag if payment not settled and move is into production columns
    const dragged = orders[startCol][source.index];
    const blockedTargets: AllColumnKey[] = ["COOKING", "READY", "DONE", "ON_HOLD"];
    const requiresPayment =
      dragged.payment_status &&
      !["PAID"].includes(dragged.payment_status) &&
      ["REFUNDED", "REFUNDED_PARTIAL", "DISPUTED", "ON_HOLD", "FAILED", "UNPAID", "PENDING"].includes(
        dragged.payment_status,
      );
    if (requiresPayment && blockedTargets.includes(endCol)) {
      return;
    }

    const prev = orders;
    const optimistic = moveOrder(orders, startCol, endCol, source.index, destination.index);
    setOrders(optimistic);

    try {
      await api.patch(`/api/orders/${draggableId}/status`, { status: endCol });
    } catch (err) {
      console.error("Failed to sync status", err);
      // Optionally revert state here
      setOrders(prev);
    }
  };

  const advanceOrder = async (order: Order, current: AllColumnKey) => {
    const next = STATUS_FLOW[current];
    if (!next) return;
    const blockedTargets: AllColumnKey[] = ["COOKING", "READY", "DONE", "ON_HOLD"];
    const requiresPayment =
      order.payment_status &&
      !["PAID"].includes(order.payment_status) &&
      ["REFUNDED", "REFUNDED_PARTIAL", "DISPUTED", "ON_HOLD", "FAILED", "UNPAID", "PENDING"].includes(
        order.payment_status,
      );
    if (requiresPayment && blockedTargets.includes(next)) {
      return;
    }

    const prev = orders;
    const sourceIdx = orders[current].findIndex((o) => o.id === order.id);
    if (sourceIdx === -1) return;
    const optimistic = moveOrder(orders, current, next, sourceIdx, 0);
    setOrders(optimistic);

    try {
      await api.patch(`/api/orders/${order.id}/status`, { status: next });
    } catch (err) {
      console.error("Failed to advance status", err);
      setOrders(prev);
    }
  };

  const toggleHistory = async (order: Order) => {
    const isOpen = openHistoryId === order.id;
    if (isOpen) {
      setOpenHistoryId(null);
      return;
    }
    if (history[order.id]) {
      setOpenHistoryId(order.id);
      return;
    }
    setHistoryLoading((p) => ({ ...p, [order.id]: true }));
    try {
      const res = await api.get(`/api/orders/${order.id}/history`);
      setHistory((p) => ({ ...p, [order.id]: res.data.messages || [] }));
      setOpenHistoryId(order.id);
    } catch (err) {
      console.error("Failed to load history", err);
    } finally {
      setHistoryLoading((p) => ({ ...p, [order.id]: false }));
    }
  };

  const handlePickupTimeSave = async (order: Order, timeValue: string) => {
    try {
      // Combine today with provided time (local) to ISO
      const today = new Date();
      const [hh, mm] = timeValue.split(":");
      today.setHours(Number(hh || 0), Number(mm || 0), 0, 0);
      await api.patch(`/api/orders/${order.id}/status`, {
        status: order.status || "NEW",
        requested_pickup_time: today.toISOString(),
      });
      // refresh local state
      setOrders((prev) => {
        const copy = { ...prev };
        (Object.keys(copy) as ColumnKey[]).forEach((col) => {
          copy[col] = copy[col].map((o) =>
            o.id === order.id ? { ...o, pickup_time: timeValue } : o,
          ) as Order[];
        });
        return copy;
      });
    } catch (err) {
      console.error("Failed to save pickup time", err);
    }
  };

  return (
    <div className="h-screen flex flex-col bg-slate-100">
      <header className="bg-white p-4 border-b flex justify-between items-center sticky top-0 z-10">
        <h1 className="text-2xl font-black text-slate-800 tracking-tight">
          GASTRO<span className="text-blue-600">DIRECT</span>
        </h1>
        <div className="flex gap-2">
          <span className="w-3 h-3 bg-green-500 rounded-full animate-pulse" />
          <span className="text-sm font-bold text-slate-600">Online</span>
        </div>
      </header>

      <DragDropContext onDragEnd={onDragEnd}>
        <div className="flex-1 overflow-y-auto p-4">
          <div className="grid gap-4 grid-cols-1 md:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
            {Object.entries(COLUMNS).map(([colId, colDef]) => (
              <div
                key={colId}
                className={`rounded-xl flex flex-col max-h-full ${colDef.color} shadow-inner`}
              >
                <div className="p-4 pb-2">
                  <h2 className="text-lg font-black uppercase text-slate-700 flex justify-between">
                    {colDef.title}
                    <span className="bg-white px-2 rounded text-sm border">{orders[colId as ColumnKey]?.length || 0}</span>
                  </h2>
                </div>

                <Droppable droppableId={colId}>
                  {(provided, snapshot) => (
                    <div
                      {...provided.droppableProps}
                      ref={provided.innerRef}
                      className={`flex-1 p-3 overflow-y-auto min-h-[150px] transition-colors ${
                        snapshot.isDraggingOver ? "bg-black/5" : ""
                      }`}
                    >
                      {orders[colId as ColumnKey]?.map((order, index) => (
                        <OrderCard
                          key={order.id}
                          index={index}
                          {...order}
                          status={order.status}
                          onAdvance={() => advanceOrder(order, colId as ColumnKey)}
                          onPickupTimeSave={
                            order.order_type === "PICKUP"
                              ? (time) => handlePickupTimeSave(order, time)
                              : undefined
                          }
                          onToggleHistory={() => toggleHistory(order)}
                          historyOpen={openHistoryId === order.id}
                          historyItems={history[order.id]}
                          historyLoading={historyLoading[order.id]}
                        />
                      ))}
                      {provided.placeholder}
                    </div>
                  )}
              </Droppable>
            </div>
          ))}
        </div>
      </div>
      </DragDropContext>
    </div>
  );
};
