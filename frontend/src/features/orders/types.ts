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
};
