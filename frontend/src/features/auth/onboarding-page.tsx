import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { Store, Wrench, GraduationCap, ShoppingBag } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import { useAuth } from "@/hooks/use-auth";

const BUSINESS_TYPES = [
  { id: "GASTRONOMY", label: "Gastronomie / Imbiss", icon: Store },
  { id: "CRAFTSMANSHIP", label: "Handwerk & Service", icon: Wrench },
  { id: "DRIVING_SCHOOL", label: "Fahrschule", icon: GraduationCap },
  { id: "RETAIL", label: "Einzelhandel / Kiosk", icon: ShoppingBag },
];

export const OnboardingPage = () => {
  const navigate = useNavigate();
  const { refreshUser, user, isLoading } = useAuth();
  const { register, handleSubmit, watch, setValue } = useForm({
    defaultValues: {
      name: "",
      slug: "",
      business_type: "GASTRONOMY",
      address: "",
    },
  });

  const selectedType = watch("business_type");

  const registerMutation = useMutation({
    mutationFn: async (data: any) => api.post("/api/onboarding/register", data),
    onSuccess: async () => {
      await refreshUser();
      navigate("/dashboard");
    },
  });

  useEffect(() => {
    if (!isLoading && !user) {
      navigate("/login");
    }
  }, [isLoading, user, navigate]);

  if (isLoading || !user) {
    return null;
  }

  const onNameChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const val = e.target.value;
    const slug = val
      .toLowerCase()
      .replace(/ä/g, "ae")
      .replace(/ö/g, "oe")
      .replace(/ü/g, "ue")
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "");
    setValue("slug", slug);
  };

  return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center p-4">
      <Card className="w-full max-w-xl shadow-lg">
        <CardHeader>
          <CardTitle className="text-2xl text-center">Willkommen bei GastroDirect! 👋</CardTitle>
          <p className="text-center text-slate-500">Richte dein Geschäft in weniger als 1 Minute ein.</p>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit((d) => registerMutation.mutate(d))} className="space-y-6">
            <div className="space-y-3">
              <label className="text-sm font-bold text-slate-700">Was machst du?</label>
              <div className="grid grid-cols-2 gap-3">
                {BUSINESS_TYPES.map((type) => (
                  <button
                    type="button"
                    key={type.id}
                    onClick={() => setValue("business_type", type.id)}
                    className={`border rounded-lg p-3 flex flex-col items-center gap-2 transition-all ${
                      selectedType === type.id
                        ? "border-[color:var(--accent-500)] bg-[color:var(--accent-50)] text-[color:var(--accent-700)]"
                        : "border-slate-200 hover:border-slate-300"
                    }`}
                  >
                    <type.icon className="w-6 h-6" />
                    <span className="text-xs font-medium">{type.label}</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-2">
              <label className="text-sm font-bold">Name deines Geschäfts</label>
              <Input
                {...register("name", { required: true })}
                onChange={(e) => {
                  register("name").onChange(e);
                  onNameChange(e);
                }}
                placeholder="z.B. Ali's Gemüse Kebab"
              />
            </div>

            <div className="space-y-2">
              <label className="text-sm font-bold">Deine URL (Shop ID)</label>
              <div className="flex items-center">
                <span className="text-slate-400 text-sm bg-slate-100 px-3 py-2 border border-r-0 rounded-l-md">
                  gastro.direct/
                </span>
                <Input {...register("slug", { required: true })} className="rounded-l-none" placeholder="alis-gemuese-kebab" />
              </div>
              <p className="text-xs text-slate-500">Nur Kleinbuchstaben, Zahlen und Bindestrich.</p>
            </div>

            <div className="space-y-2">
              <label className="text-sm font-bold">Adresse (optional)</label>
              <Input {...register("address")} placeholder="Straße, PLZ, Stadt" />
            </div>

            <Button className="w-full" size="lg" disabled={registerMutation.isPending}>
              {registerMutation.isPending ? "Richte ein..." : "Kostenlos starten 🚀"}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
};
