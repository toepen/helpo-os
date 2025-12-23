import { useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { driverApi } from "@/lib/driver-api";

export const DriverLoginPage = () => {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const presetTenant = useMemo(() => params.get("tenant") || "", [params]);
  const [tenantId, setTenantId] = useState(presetTenant);
  const [pin, setPin] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async () => {
    if (!tenantId.trim() || !pin.trim()) {
      setError("Bitte Betriebs-Code und PIN eingeben.");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await driverApi.post("/api/driver/login", {
        tenant_id: tenantId.trim(),
        pin_code: pin.trim(),
      });
      const token = res.data?.token;
      if (token) {
        window.localStorage.setItem("driverToken", token);
        window.localStorage.setItem("driverTenant", tenantId.trim());
        navigate("/driver/orders");
      } else {
        setError("Login fehlgeschlagen.");
      }
    } catch (err: any) {
      setError(err?.response?.data?.detail || "PIN ungültig.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle>🚗 Fahrer Login</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div>
            <label className="block text-sm font-bold mb-1">Betriebs-Code</label>
            <Input value={tenantId} onChange={(e) => setTenantId(e.target.value)} placeholder="z.B. test-gastro" />
          </div>
          <div>
            <label className="block text-sm font-bold mb-1">PIN</label>
            <Input value={pin} onChange={(e) => setPin(e.target.value)} placeholder="4-stellig" type="password" />
          </div>
          {error ? <p className="text-sm text-rose-600">{error}</p> : null}
          <Button className="w-full" onClick={handleSubmit} disabled={loading}>
            {loading ? "Anmelden..." : "Anmelden"}
          </Button>
          <p className="text-xs text-slate-500">Bei Problemen bitte den Betreiber kontaktieren.</p>
        </CardContent>
      </Card>
    </div>
  );
};
