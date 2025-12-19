import { useQuery } from "@tanstack/react-query";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Loader2 } from "lucide-react";
import { api } from "@/lib/api";
import { MetricsBar } from "./metrics-bar";

type Review = {
  id: number;
  order_id: string;
  rating: number;
  comment?: string;
  created_at?: string;
};

type OptOut = { phone: string; until?: string };

export const ReviewsPage = () => {
  const { data, isLoading } = useQuery({
    queryKey: ["reviews"],
    queryFn: async () =>
      (await api.get("/api/reports/reviews")).data as { reviews: Review[]; optouts: OptOut[]; metrics: any },
  });

  if (isLoading) return <Loader2 className="animate-spin" />;

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-black text-slate-900">Feedback & Opt-Outs</h1>

      {data?.metrics ? <MetricsBar metrics={data.metrics} /> : null}

      <Card>
        <CardHeader>
          <CardTitle>Kundenbewertungen</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          {data?.reviews?.length ? (
            data.reviews.map((r) => (
              <div key={r.id} className="border-b pb-2 last:border-0">
                <div className="flex items-center gap-2 text-sm">
                  <Badge variant={r.rating >= 4 ? "default" : "destructive"}>{r.rating}★</Badge>
                  <span className="font-mono text-xs text-slate-500">Order {r.order_id}</span>
                  {r.created_at ? <span className="text-xs text-slate-400">{new Date(r.created_at).toLocaleString()}</span> : null}
                </div>
                {r.comment ? <p className="text-sm text-slate-700 mt-1">{r.comment}</p> : null}
              </div>
            ))
          ) : (
            <p className="text-sm text-slate-500">Noch keine Bewertungen.</p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Marketing Opt-Outs (letzte 30 Tage)</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {data?.optouts?.length ? (
            data.optouts.map((o) => (
              <div key={o.phone} className="flex justify-between text-sm text-slate-700 border-b pb-1 last:border-0">
                <span>{o.phone}</span>
                <span className="text-xs text-slate-500">
                  {o.until ? `gesperrt bis ${new Date(o.until).toLocaleDateString()}` : "aktiv"}
                </span>
              </div>
            ))
          ) : (
            <p className="text-sm text-slate-500">Keine Abmeldungen.</p>
          )}
        </CardContent>
      </Card>
    </div>
  );
};
