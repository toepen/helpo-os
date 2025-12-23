import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { PageToolbar } from "@/components/layout/page-toolbar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { MessageCircle, Star } from "lucide-react";
import { api } from "@/lib/api";
import { MetricsBar } from "./metrics-bar";
import { useTenantSettings } from "@/hooks/use-tenant-settings";

type Review = {
  id: number;
  order_id: string;
  rating: number;
  comment?: string;
  created_at?: string;
};

type OptOut = { phone: string; until?: string };

export const ReviewsPage = () => {
  const { data: settings } = useTenantSettings();
  const [ratingFilter, setRatingFilter] = useState<string>("all");
  const [activeTab, setActiveTab] = useState<"reviews" | "optouts">("reviews");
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

  if (isLoading) return <MessageCircle className="animate-spin" />;

  return (
    <div className="space-y-6">
      <PageToolbar
        title="Feedback"
        subtitle="Bewertungen und Opt-outs."
        filters={[
          <Button
            key="reviews"
            size="sm"
            variant={activeTab === "reviews" ? "primary" : "secondary"}
            onClick={() => setActiveTab("reviews")}
          >
            <Star className="h-4 w-4 mr-2" />
            Kundenbewertungen
          </Button>,
          <Button
            key="optouts"
            size="sm"
            variant={activeTab === "optouts" ? "primary" : "secondary"}
            onClick={() => setActiveTab("optouts")}
          >
            <MessageCircle className="h-4 w-4 mr-2" />
            Marketing Opt-Outs
          </Button>,
        ]}
      />

      {(settings?.feature_flags?.reviews_metrics ?? true) && data?.metrics ? <MetricsBar metrics={data.metrics} /> : null}

      {activeTab === "reviews" && (settings?.feature_flags?.reviews_list ?? true) ? (
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between gap-2">
              <CardTitle>Kundenbewertungen</CardTitle>
              <div className="flex flex-wrap gap-2">
                {[
                  { key: "all", label: "Alle", icon: <Star className="h-4 w-4" /> },
                  { key: "4", label: ">= 4★", icon: <Star className="h-4 w-4" /> },
                  { key: "3", label: ">= 3★", icon: <Star className="h-4 w-4" /> },
                  { key: "2", label: ">= 2★", icon: <Star className="h-4 w-4" /> },
                ].map((chip) => (
                  <Button
                    key={chip.key}
                    size="sm"
                    variant={ratingFilter === chip.key ? "default" : "secondary"}
                    onClick={() => setRatingFilter(chip.key)}
                  >
                    {chip.icon}
                    <span className="ml-2">{chip.label}</span>
                  </Button>
                ))}
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            {filtered?.length ? (
              filtered.map((r) => (
                <div key={r.id} className="border-b pb-2 last:border-0">
                  <div className="flex items-center gap-2 text-sm">
                    <Badge variant={r.rating >= 4 ? "default" : "destructive"}>{r.rating}★</Badge>
                    <span className="font-mono text-xs text-slate-500">Order {r.order_id}</span>
                    {r.created_at ? (
                      <span className="text-xs text-slate-400">{new Date(r.created_at).toLocaleString()}</span>
                    ) : null}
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
              <span className="text-xs text-slate-500">Seite {page}</span>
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
      ) : null}

      {activeTab === "optouts" && (settings?.feature_flags?.reviews_optouts ?? true) ? (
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
      ) : null}
    </div>
  );
};
