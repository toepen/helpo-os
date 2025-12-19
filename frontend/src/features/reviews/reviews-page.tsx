import { useMemo, useState } from "react";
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
  const [ratingFilter, setRatingFilter] = useState<string>("all");
  const [page, setPage] = useState(1);
  const pageSize = 10;
  const { data, isLoading } = useQuery({
    queryKey: ["reviews", page],
    queryFn: async () =>
      (await api.get("/api/reports/reviews", { params: { limit: pageSize, offset: (page - 1) * pageSize } })).data as {
        reviews: Review[];
        optouts: OptOut[];
        metrics: any;
        pagination?: { returned: number };
      },
  });

  if (isLoading) return <Loader2 className="animate-spin" />;

  const filtered = useMemo(() => {
    if (!data?.reviews) return [];
    let list = [...data.reviews];
    list.sort((a, b) => (b.created_at || "").localeCompare(a.created_at || ""));
    if (ratingFilter !== "all") {
      const min = parseInt(ratingFilter, 10);
      list = list.filter((r) => r.rating >= min);
    }
    return list;
  }, [data?.reviews, ratingFilter]);

  const returned = data?.pagination?.returned ?? filtered.length;

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-black text-slate-900">Feedback & Opt-Outs</h1>

      {data?.metrics ? <MetricsBar metrics={data.metrics} /> : null}

      <Card>
        <CardHeader>
          <div className="flex items-center justify-between gap-2">
            <CardTitle>Kundenbewertungen</CardTitle>
            <select
              value={ratingFilter}
              onChange={(e) => setRatingFilter(e.target.value)}
              className="text-sm border rounded-md px-2 py-1 bg-white shadow-sm"
            >
              <option value="all">Alle</option>
              <option value="4">&gt;= 4★</option>
              <option value="3">&gt;= 3★</option>
              <option value="2">&gt;= 2★</option>
            </select>
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          {filtered?.length ? (
            filtered.map((r) => (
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
          <div className="flex items-center gap-2 justify-end pt-2">
            <button
              className="text-sm px-2 py-1 border rounded disabled:opacity-50"
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              disabled={page === 1}
            >
              Zurück
            </button>
            <span className="text-xs text-slate-500">
              Seite {page}
            </span>
            <button
              className="text-sm px-2 py-1 border rounded disabled:opacity-50"
              onClick={() => setPage((p) => p + 1)}
              disabled={returned < pageSize}
            >
              Weiter
            </button>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Marketing Opt-Outs (letzte 30 Tage)</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {data?.optouts?.length ? (
            data.optouts.map((o) => {
              const untilDate = o.until ? new Date(o.until) : null;
              const daysLeft =
                untilDate && !Number.isNaN(untilDate.getTime())
                  ? Math.ceil((untilDate.getTime() - Date.now()) / (1000 * 60 * 60 * 24))
                  : null;
              return (
                <div key={o.phone} className="flex justify-between text-sm text-slate-700 border-b pb-1 last:border-0">
                  <span>{o.phone}</span>
                  <span className="text-xs text-slate-500">
                    {untilDate
                      ? `gesperrt bis ${untilDate.toLocaleDateString()}${daysLeft ? ` (${daysLeft} Tage)` : ""}`
                      : "aktiv"}
                  </span>
                </div>
              );
            })
          ) : (
            <p className="text-sm text-slate-500">Keine Abmeldungen.</p>
          )}
        </CardContent>
      </Card>
    </div>
  );
};
