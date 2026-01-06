import { useEffect, useMemo, useState } from "react";
import { DragDropContext, Droppable, DropResult } from "@hello-pangea/dnd";

import { OrderCard } from "@/components/order-card";
import { api } from "@/lib/api";
import { OrderCardData } from "@/features/orders/types";
import { format } from "date-fns";
import { useTenantSettings } from "@/hooks/use-tenant-settings";
import { normalizePrintingConfig, printReceipt } from "@/lib/printing";
import { Switch } from "@/components/ui/switch";

// Column Definitions
const COLUMNS = {
  NEW: {
    id: "NEW",
    title: "Neu",
    accentHeader: "bg-slate-50",
    accentText: "text-slate-700",
    accentPill: "bg-slate-600 text-white border-transparent",
  },
  PAID: {
    id: "PAID",
    title: "Bezahlt",
    accentHeader: "bg-emerald-50",
    accentText: "text-emerald-700",
    accentPill: "bg-emerald-600 text-white border-transparent",
  },
  COOKING: {
    id: "COOKING",
    title: "Zubereitung",
    accentHeader: "bg-amber-50",
    accentText: "text-amber-700",
    accentPill: "bg-amber-600 text-white border-transparent",
  },
  ON_THE_WAY: {
    id: "ON_THE_WAY",
    title: "Unterwegs",
    accentHeader: "bg-indigo-50",
    accentText: "text-indigo-700",
    accentPill: "bg-indigo-600 text-white border-transparent",
  },
  READY: {
    id: "READY",
    title: "Abholbereit",
    accentHeader: "bg-teal-50",
    accentText: "text-teal-700",
    accentPill: "bg-teal-600 text-white border-transparent",
  },
} as const;

type ColumnKey = keyof typeof COLUMNS;
type AllColumnKey = ColumnKey | "DONE";

const STATUS_FLOW: Record<AllColumnKey, AllColumnKey | null> = {
  NEW: "COOKING",
  PAID: "COOKING",
  COOKING: "READY",
  READY: "DONE",
  ON_THE_WAY: "DONE",
  DONE: null,
};

const completedStatuses = new Set(["DONE", "DELIVERED", "CANCELLED"]);
const inTransitStatuses = new Set(["ASSIGNED", "PICKED_UP"]);

const getColumnForOrder = (order: Order): AllColumnKey => {
  if (order.status && completedStatuses.has(order.status)) {
    return "DONE";
  }
  if (
    order.order_type === "DELIVERY" &&
    order.delivery_status &&
    inTransitStatuses.has(order.delivery_status)
  ) {
    return "ON_THE_WAY";
  }
  if (order.status === "READY") return "READY";
  if (order.status === "COOKING") return "COOKING";
  if (!order.status || order.status === "NEW" || order.status === "PENDING_PAYMENT") {
    return order.payment_status === "PAID" ? "PAID" : "NEW";
  }
  return "NEW";
};

const isTrackingActive = (order: Order) =>
  !!order.delivery_tracking_url &&
  !!order.delivery_status &&
  inTransitStatuses.has(order.delivery_status);

const getStatusForColumn = (column: AllColumnKey, current?: string) => {
  if (column === "NEW") return "NEW";
  if (column === "COOKING") return "COOKING";
  if (column === "READY") return "READY";
  if (column === "DONE") return "DONE";
  return current;
};

type Order = OrderCardData;
type Driver = { id: string; name: string; is_active: boolean };

// Basic state mover used for optimistic UI
const moveOrder = (
  state: Record<AllColumnKey, Order[]>,
  from: AllColumnKey,
  to: AllColumnKey,
  sourceIdx: number,
  destIdx: number,
  statusForTarget?: string,
) => {
  const newState: Record<AllColumnKey, Order[]> = {
    NEW: [...state.NEW],
    PAID: [...state.PAID],
    COOKING: [...state.COOKING],
    ON_THE_WAY: [...state.ON_THE_WAY],
    READY: [...state.READY],
    DONE: [...state.DONE],
  };
  const [moved] = newState[from].splice(sourceIdx, 1);
  if (moved && statusForTarget) {
    moved.status = statusForTarget;
  }
  if (moved) {
    newState[to].splice(destIdx, 0, moved);
  }
  return newState;
};

const updateOrderInState = (
  prev: Record<AllColumnKey, Order[]>,
  orderId: string,
  updater: (order: Order) => Order,
) => {
  let updated: Order | null = null;
  const next = Object.keys(prev).reduce((acc, col) => {
    const key = col as AllColumnKey;
    acc[key] = prev[key].filter((order) => {
      if (order.id === orderId) {
        updated = updater(order);
        return false;
      }
      return true;
    });
    return acc;
  }, {} as Record<AllColumnKey, Order[]>);

  if (!updated) return prev;
  const target = getColumnForOrder(updated);
  next[target] = [updated, ...(next[target] || [])];
  return next;
};

export const KanbanBoard = () => {
  const { data: settings } = useTenantSettings();
  const [orders, setOrders] = useState<Record<AllColumnKey, Order[]>>({
    NEW: [],
    PAID: [],
    COOKING: [],
    ON_THE_WAY: [],
    READY: [],
    DONE: [],
  });
  const [openHistoryId, setOpenHistoryId] = useState<string | null>(null);
  const [history, setHistory] = useState<Record<string, any[]>>({});
  const [historyLoading, setHistoryLoading] = useState<Record<string, boolean>>({});
  const [driverLoading, setDriverLoading] = useState<Record<string, boolean>>({});
  const [drivers, setDrivers] = useState<Driver[]>([]);
  const canMoveStatus = settings?.feature_flags?.orders_move_status ?? true;
  const driversEnabled = settings?.feature_flags?.drivers ?? true;
  const printingConfig = useMemo(() => {
    const base = normalizePrintingConfig(settings?.feature_flags);
    return {
      ...base,
      imprintText: settings?.address_imprint || "",
      vatRate: settings?.vat_rate_percent ?? 19,
    };
  }, [settings]);
  const [printOnAccept, setPrintOnAccept] = useState(() => {
    const stored = localStorage.getItem("helpo_print_on_accept");
    if (stored !== null) return stored === "true";
    return printingConfig.printOnAccept;
  });

  const markPrinted = (orderId: string) => {
    const key = "helpo_printed_orders";
    const current = JSON.parse(localStorage.getItem(key) || "{}") as Record<string, string>;
    current[orderId] = new Date().toISOString();
    localStorage.setItem(key, JSON.stringify(current));
  };

  const getPrintedAt = (orderId: string) => {
    const key = "helpo_printed_orders";
    const current = JSON.parse(localStorage.getItem(key) || "{}") as Record<string, string>;
    return current[orderId] || null;
  };

  const hasPrinted = (orderId: string) => !!getPrintedAt(orderId);

  const formatPrintedAt = (orderId: string) => {
    const ts = getPrintedAt(orderId);
    if (!ts) return "";
    const date = new Date(ts);
    if (Number.isNaN(date.getTime())) return "";
    const hours = String(date.getHours()).padStart(2, "0");
    const minutes = String(date.getMinutes()).padStart(2, "0");
    return `${hours}:${minutes}`;
  };

  const printOrder = (order: Order) => {
    if (!printingConfig.enabled) return;
    printReceipt(
      {
        id: order.id,
        order_code: order.order_code,
        created_at: order.createdAt,
        payment_method: order.payment_method,
        payment_status: order.payment_status,
        total_cents: order.total,
        customer_name: order.customerName,
        customer_phone: order.phone,
        address: order.address,
        items: order.items,
      },
      printingConfig,
    );
  };

  const confirmReprintIfNeeded = (order: Order) => {
    if (!hasPrinted(order.id)) return true;
    return window.confirm("Bon wurde bereits gedruckt. Nochmal drucken?");
  };

  const isAndroid = typeof navigator !== "undefined" && /Android/i.test(navigator.userAgent || "");

  useEffect(() => {
    const fetchOrders = async () => {
      try {
        const res = await api.get("/api/orders");
        const data = (res.data as any[]) || [];
        const mapped: Record<AllColumnKey, Order[]> = {
          NEW: [],
          PAID: [],
          COOKING: [],
          ON_THE_WAY: [],
          READY: [],
          DONE: [],
        };
        data.forEach((o: any) => {
          const order: Order = {
            id: o.id,
            order_code: o.order_code,
            customerHash: o.customer_name || o.id,
            customerName: o.customer_name || undefined,
            phone: o.customer_phone_id,
            address:
              o.order_type === "DELIVERY"
                ? o.delivery_address_json?.formatted || o.delivery_address_json?.street
                : undefined,
            items:
              (o.items || []).map((item: any) => ({
                name: item.name,
                quantity: item.quantity,
                notes: item.customization || item.notes,
              })) || [],
            createdAt: o.created_at || o.createdAt || new Date().toISOString(),
            total: o.total_cents || o.total || 0,
            pickup_time: o.requested_pickup_time
              ? format(new Date(o.requested_pickup_time), "HH:mm")
              : undefined,
            order_type: o.order_type,
            status: o.status,
            payment_status: o.payment_status,
            payment_method: o.payment_method,
            delivery_provider: o.delivery_provider,
            delivery_tracking_url: o.delivery_tracking_url,
            delivery_status: o.delivery_status,
            driver_id: o.driver_id,
            driver_location: o.driver_location,
          };
          if (printingConfig.enabled && printingConfig.autoPrint && !hasPrinted(order.id)) {
            printOrder(order);
            markPrinted(order.id);
          }
          const target = getColumnForOrder(order);
          mapped[target].push(order);
        });
        setOrders(mapped);
      } catch (err) {
        console.error("Failed to load orders", err);
      }
    };
    fetchOrders();
  }, [printingConfig.autoPrint, printingConfig.enabled, printingConfig.provider]);

  useEffect(() => {
    localStorage.setItem("helpo_print_on_accept", String(printOnAccept));
  }, [printOnAccept]);
  useEffect(() => {
    const stored = localStorage.getItem("helpo_print_on_accept");
    if (stored === null) {
      setPrintOnAccept(printingConfig.printOnAccept);
    }
  }, [printingConfig.printOnAccept]);

  useEffect(() => {
    if (!driversEnabled) return;
    const fetchDrivers = async () => {
      try {
        const res = await api.get("/api/drivers");
        const list = (res.data as Driver[]) || [];
        setDrivers(list.filter((d) => d.is_active));
      } catch (err) {
        console.error("Failed to load drivers", err);
      }
    };
    fetchDrivers();
  }, [driversEnabled]);

  // Handle Drag End
  const onDragEnd = async (result: DropResult) => {
    if (!canMoveStatus) return;
    const { source, destination, draggableId } = result;

    if (!destination) return;
    if (source.droppableId === destination.droppableId && source.index === destination.index) return;

    const startCol = source.droppableId as AllColumnKey;
    const endCol = destination.droppableId as AllColumnKey;

    // Block drag if payment not settled and move is into production columns
    const dragged = orders[startCol][source.index];
    const blockedTargets: AllColumnKey[] = ["COOKING", "READY", "DONE", "ON_THE_WAY"];
    const blockedPaymentStatuses = new Set(["REFUNDED", "REFUNDED_PARTIAL", "DISPUTED", "ON_HOLD", "FAILED"]);
    const requiresPayment = !!dragged.payment_status && blockedPaymentStatuses.has(dragged.payment_status);
    if (requiresPayment && blockedTargets.includes(endCol)) {
      return;
    }
    if (endCol === "PAID" || endCol === "ON_THE_WAY") {
      return;
    }

    const prev = orders;
    const statusForTarget = getStatusForColumn(endCol, dragged.status);
    const optimistic = moveOrder(
      orders,
      startCol,
      endCol,
      source.index,
      destination.index,
      statusForTarget,
    );
    setOrders(optimistic);

    try {
      const movedOrder = orders[startCol].find((o) => o.id === draggableId) || dragged;
      if (
        printOnAccept &&
        printingConfig.enabled &&
        statusForTarget === "COOKING" &&
        !hasPrinted(movedOrder.id)
      ) {
        printOrder(movedOrder);
        markPrinted(movedOrder.id);
      }
      if (statusForTarget) {
        await api.patch(`/api/orders/${draggableId}/status`, { status: statusForTarget });
      }
    } catch (err) {
      console.error("Failed to sync status", err);
      // Optionally revert state here
      setOrders(prev);
    }
  };

  const advanceOrder = async (order: Order, current: AllColumnKey) => {
    if (!canMoveStatus) return;
    const next = STATUS_FLOW[current];
    if (!next) return;
    const blockedTargets: AllColumnKey[] = ["COOKING", "READY", "DONE", "ON_THE_WAY"];
    const blockedPaymentStatuses = new Set(["REFUNDED", "REFUNDED_PARTIAL", "DISPUTED", "ON_HOLD", "FAILED"]);
    const requiresPayment = !!order.payment_status && blockedPaymentStatuses.has(order.payment_status);
    if (requiresPayment && blockedTargets.includes(next)) {
      return;
    }

    const prev = orders;
    const sourceIdx = orders[current].findIndex((o) => o.id === order.id);
    if (sourceIdx === -1) return;
    if (next === "PAID" || next === "ON_THE_WAY") return;
    const statusForTarget = getStatusForColumn(next, order.status);
    const optimistic = moveOrder(orders, current, next, sourceIdx, 0, statusForTarget);
    setOrders(optimistic);

    try {
      if (printOnAccept && printingConfig.enabled && next === "COOKING" && !hasPrinted(order.id)) {
        printOrder(order);
        markPrinted(order.id);
      }
      if (statusForTarget) {
        await api.patch(`/api/orders/${order.id}/status`, { status: statusForTarget });
      }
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
      setOrders((prev) =>
        updateOrderInState(prev, order.id, (current) => ({ ...current, pickup_time: timeValue })),
      );
    } catch (err) {
      console.error("Failed to save pickup time", err);
    }
  };

  const handleRequestDriver = async (order: Order) => {
    if (!settings?.delivery_provider || settings.delivery_provider === "NONE") return;
    setDriverLoading((p) => ({ ...p, [order.id]: true }));
    try {
      const res = await api.post(`/api/orders/${order.id}/request_driver`);
      const { tracking_url, delivery_status, delivery_provider } = res.data || {};
      setOrders((prev) =>
        updateOrderInState(prev, order.id, (current) => ({
          ...current,
          delivery_tracking_url: tracking_url || current.delivery_tracking_url,
          delivery_status: delivery_status || "REQUESTED",
          delivery_provider: delivery_provider || current.delivery_provider,
        })),
      );
    } catch (err) {
      console.error("Failed to request driver", err);
    } finally {
      setDriverLoading((p) => ({ ...p, [order.id]: false }));
    }
  };

  const handleAssignDriver = async (order: Order, driverId: string) => {
    try {
      await api.post(`/api/orders/${order.id}/assign_driver`, { driver_id: driverId });
      setOrders((prev) =>
        updateOrderInState(prev, order.id, (current) => ({
          ...current,
          driver_id: driverId,
          delivery_status: "ASSIGNED",
        })),
      );
    } catch (err) {
      console.error("Failed to assign driver", err);
    }
  };

  return (
    <div className="flex flex-col gap-4">
      {!canMoveStatus ? (
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          Statusänderungen sind deaktiviert. Bitte aktiviere „Orders: Status ändern“ in den Einstellungen.
        </div>
      ) : null}
      {printingConfig.enabled && printingConfig.provider === "rawbt" && !isAndroid ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
          RawBT benötigt Android. Bitte nutze das Tablet oder stelle auf „Browser drucken“ um.
        </div>
      ) : null}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white px-4 py-3">
        <div>
          <p className="text-sm font-semibold text-slate-900">Live-Bestellungen</p>
          <p className="text-xs text-slate-500">Schnell drucken oder direkt weiterziehen.</p>
        </div>
        <div className="flex flex-wrap items-center gap-4">
          <div className="flex items-center gap-2 text-xs font-semibold text-slate-600">
            <Switch
              checked={printOnAccept}
              onCheckedChange={setPrintOnAccept}
              disabled={!printingConfig.enabled}
            />
            Beim Annehmen drucken
          </div>
          <button
            type="button"
            className="text-xs font-semibold text-slate-500 hover:text-slate-700"
            onClick={() => window.location.assign("/dashboard/printing")}
          >
            Drucker einrichten
          </button>
        </div>
      </div>

      <DragDropContext onDragEnd={onDragEnd}>
        <div className={`flex-1 overflow-y-auto ${!canMoveStatus ? "opacity-80" : ""}`}>
          <div className="flex gap-4 overflow-x-auto pb-2">
            {Object.entries(COLUMNS).map(([colId, colDef]) => {
              const liveCount = (orders[colId as ColumnKey] || []).filter(isTrackingActive).length;
              return (
              <div
                key={colId}
                className="rounded-2xl flex flex-col min-w-[280px] max-w-[320px] bg-white shadow-sm"
              >
                <div className={`rounded-t-2xl p-4 pb-2 ${colDef.accentHeader}`}>
                  <h2 className="text-base font-medium text-slate-700 flex justify-between">
                    {colDef.title}
                    <span className="flex items-center gap-2">
                      {!canMoveStatus ? (
                        <span className="inline-flex items-center gap-1 rounded-full border border-slate-200 bg-white px-2 py-0.5 text-[10px] text-slate-500">
                          🔒 Gesperrt
                        </span>
                      ) : null}
                      {liveCount > 0 ? (
                        <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[10px] text-emerald-700 uppercase tracking-wide">
                          Live {liveCount}
                        </span>
                      ) : null}
                      <span className={`px-2 rounded-full text-xs border ${colDef.accentPill}`}>
                        {orders[colId as ColumnKey]?.length || 0}
                      </span>
                    </span>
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
                          onAdvance={canMoveStatus ? () => advanceOrder(order, colId as ColumnKey) : undefined}
                          dragDisabled={!canMoveStatus}
                          onRequestDriver={
                            order.order_type === "DELIVERY"
                              ? () => handleRequestDriver(order)
                              : undefined
                          }
                          driverLoading={driverLoading[order.id]}
                          driverEnabled={settings?.delivery_provider !== "NONE"}
                          drivers={drivers}
                          assignedDriverId={order.driver_id}
                          onAssignDriver={
                            driversEnabled && colId === "READY"
                              ? (driverId) => handleAssignDriver(order, driverId)
                              : undefined
                          }
                          canPrint={printingConfig.enabled}
                          onPrint={
                            printingConfig.enabled
                              ? () =>
                                  (() => {
                                    if (!confirmReprintIfNeeded(order)) return;
                                    printOrder(order);
                                    markPrinted(order.id);
                                  })()
                              : undefined
                          }
                          isPrinted={hasPrinted(order.id)}
                          printedAtLabel={formatPrintedAt(order.id)}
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
          );
          })}
        </div>
      </div>
      </DragDropContext>
    </div>
  );
};
