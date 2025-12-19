type Metrics = {
  avg_rating: number;
  rating_count: number;
  refunds: number;
  disputes: number;
};

export const MetricsBar = ({ metrics }: { metrics: Metrics }) => (
  <div className="grid grid-cols-2 md:grid-cols-4 gap-2 text-sm">
    <div className="bg-slate-100 border border-slate-200 rounded-md p-3">
      <p className="text-xs text-slate-500">Ø Bewertung</p>
      <p className="text-lg font-bold">{metrics.avg_rating?.toFixed(2)} ★</p>
    </div>
    <div className="bg-slate-100 border border-slate-200 rounded-md p-3">
      <p className="text-xs text-slate-500">Anzahl Bewertungen</p>
      <p className="text-lg font-bold">{metrics.rating_count}</p>
    </div>
    <div className="bg-amber-100 border border-amber-200 rounded-md p-3">
      <p className="text-xs text-amber-700">Refunds</p>
      <p className="text-lg font-bold text-amber-800">{metrics.refunds}</p>
    </div>
    <div className="bg-red-100 border border-red-200 rounded-md p-3">
      <p className="text-xs text-red-700">Disputes</p>
      <p className="text-lg font-bold text-red-800">{metrics.disputes}</p>
    </div>
  </div>
);
