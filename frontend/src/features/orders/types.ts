export type OrderCardData = {
  id: string;
  items: { name: string; quantity: number; notes?: string }[];
  total_cents: number;
  address?: string;
  createdAt: string;
  customerHash: string;
  customerName?: string;
  pickup_time?: string;
  order_type?: string;
  status?: string;
  payment_status?: string;
  delivery_provider?: string;
  delivery_tracking_url?: string | null;
  delivery_status?: string | null;
  driver_id?: string | null;
  driver_location?: { lat: number; lng: number; ts?: string; order_id?: string } | null;
};
