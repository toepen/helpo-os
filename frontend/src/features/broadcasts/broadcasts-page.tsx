import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { api } from "@/lib/api";
import { Loader2, Send } from "lucide-react";
import { OptOutBanner } from "./optout-banner";

type Campaign = {
  id: number;
  name: string;
  template_name: string;
  target_audience: string;
  sent_count: number;
  cost_eur: number;
  status: string;
};

export const BroadcastsPage = () => {
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [template, setTemplate] = useState("");
  const [audience, setAudience] = useState("ALL");
  const [sending, setSending] = useState<number | null>(null);

  const { data: campaigns, isLoading } = useQuery({
    queryKey: ["campaigns"],
    queryFn: async () => (await api.get("/api/broadcasts")).data as Campaign[],
  });

  const createCampaign = useMutation({
    mutationFn: async () => {
      await api.post("/api/broadcasts", null, {
        params: { name, template_name: template, target_audience: audience },
      });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["campaigns"] });
      setName("");
      setTemplate("");
    },
  });

  const previewCost = useMutation({
    mutationFn: async (id: number) => (await api.post(`/api/broadcasts/${id}/cost-preview`)).data,
  });

  const sendMutation = useMutation({
    mutationFn: async (id: number) => {
      setSending(id);
      await api.post(`/api/broadcasts/${id}/send`);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["campaigns"] });
    },
    onSettled: () => setSending(null),
  });

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-black text-slate-900">Marketing Blasts</h1>
          <p className="text-sm text-slate-500">Nur Opt-in Empfänger. Unsubscribe wird respektiert.</p>
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Neue Kampagne</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <OptOutBanner />
          <div className="grid md:grid-cols-3 gap-3">
            <Input placeholder="Interner Name" value={name} onChange={(e) => setName(e.target.value)} />
            <Input placeholder="Template Name (Meta approved)" value={template} onChange={(e) => setTemplate(e.target.value)} />
            <select
              className="border rounded px-3 py-2 text-sm text-slate-700"
              value={audience}
              onChange={(e) => setAudience(e.target.value)}
            >
              <option value="ALL">Alle Opt-ins</option>
              <option value="LOST_CUSTOMERS">Vermisste Kunden (30+ Tage)</option>
            </select>
          </div>
          <Button onClick={() => createCampaign.mutate()} disabled={createCampaign.isPending || !name || !template}>
            {createCampaign.isPending ? <Loader2 className="h-4 w-4 animate-spin mr-2" /> : null}
            Speichern
          </Button>
        </CardContent>
      </Card>

      <div className="grid md:grid-cols-2 gap-4">
        {isLoading ? (
          <Loader2 className="animate-spin" />
        ) : (
          campaigns?.map((c) => (
            <Card key={c.id}>
              <CardHeader className="flex justify-between items-center">
                <CardTitle className="flex flex-col">
                  <span>{c.name}</span>
                  <span className="text-xs text-slate-500">Template: {c.template_name}</span>
                </CardTitle>
                <span className="text-xs uppercase bg-slate-100 text-slate-600 px-2 py-1 rounded">{c.status}</span>
              </CardHeader>
              <CardContent className="space-y-2">
                <div className="text-sm text-slate-600">Audience: {c.target_audience}</div>
                <div className="text-sm text-slate-600">Gesendet: {c.sent_count} · Kosten: {c.cost_eur.toFixed(2)}€</div>
                <div className="flex gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={async () => {
                      const res = await previewCost.mutateAsync(c.id);
                      alert(`Empfänger: ${res.recipients}, Kosten: ${res.cost_eur}€`);
                    }}
                  >
                    Kosten anzeigen
                  </Button>
                  <Button
                    size="sm"
                    onClick={() => sendMutation.mutate(c.id)}
                    disabled={sending === c.id}
                  >
                    {sending === c.id ? <Loader2 className="h-4 w-4 animate-spin mr-2" /> : <Send className="h-4 w-4 mr-1" />}
                    Senden
                  </Button>
                </div>
                <div className="text-xs text-slate-500">
                  Jeder Marketing-Template muss einen Unsubscribe-Button enthalten ("unsubscribe" reply).
                </div>
              </CardContent>
            </Card>
          ))
        )}
      </div>
    </div>
  );
};
