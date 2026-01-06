import { useEffect, useMemo, useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { Check, Store, Wrench, GraduationCap, ShoppingBag } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/lib/api";
import { useAuth } from "@/hooks/use-auth";
import { Checkbox } from "@/components/ui/checkbox";

const BUSINESS_TYPES = [
  { id: "GASTRONOMY", label: "Gastronomie / Imbiss", icon: Store },
  { id: "CRAFTSMANSHIP", label: "Handwerk & Service", icon: Wrench },
  { id: "DRIVING_SCHOOL", label: "Fahrschule", icon: GraduationCap },
  { id: "RETAIL", label: "Einzelhandel / Kiosk", icon: ShoppingBag },
];

declare global {
  interface Window {
    google?: any;
    FB?: any;
    fbAsyncInit?: () => void;
  }
}

export const OnboardingPage = () => {
  const navigate = useNavigate();
  const { refreshUser, user, isLoading } = useAuth();
  const [step, setStep] = useState(0);
  const [showAutoReplyHint, setShowAutoReplyHint] = useState(false);
  const [toast, setToast] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [copied, setCopied] = useState(false);
  const [waConnected, setWaConnected] = useState(false);
  const [waError, setWaError] = useState<string | null>(null);
  const [waConnecting, setWaConnecting] = useState(false);
  const waWindowRef = useRef<Window | null>(null);
  const { register, handleSubmit, watch, setValue } = useForm({
    defaultValues: {
      name: "",
      slug: "",
      business_type: "GASTRONOMY",
      address: "",
      address_location: null as { lat: number; lng: number } | null,
      opening_hours: "Mo-So: 12:00 - 22:00",
      whatsapp_business_number: "",
      whatsapp_phone_id: "",
      whatsapp_waba_id: "",
      locale: "de",
      consent_policy_url: "",
      consent_policy_version: "v1",
      consent_admin_accepted: false,
      capabilities: {
        appointments: true,
        handover: true,
      },
    },
  });

  const selectedType = watch("business_type");
  const values = watch();
  const consentAccepted = watch("consent_admin_accepted");
  const steps = ["Basis", "Kontakt", "Funktionen", "Fertig"];
  const isLastStep = step === steps.length - 1;
  const addressRef = useRef<HTMLInputElement | null>(null);
  const autocompleteRef = useRef<any>(null);
  const metaAppId = import.meta.env.VITE_META_APP_ID as string | undefined;
  const wabaConfigId = import.meta.env.VITE_WABA_CONFIG_ID as string | undefined;
  const metaSdkVersion = (import.meta.env.VITE_META_SDK_VERSION as string | undefined) || "v20.0";
  const showManualWaba = import.meta.env.VITE_SHOW_MANUAL_WABA === "true";
  const waAllowedOrigins = useMemo(() => {
    const raw = import.meta.env.VITE_WHATSAPP_EMBEDDED_SIGNUP_ORIGINS || "";
    return raw
      .split(",")
      .map((entry: string) => entry.trim())
      .filter(Boolean);
  }, []);

  const loadGoogleMaps = (apiKey: string) => {
    return new Promise<void>((resolve, reject) => {
      if (window.google && window.google.maps) {
        resolve();
        return;
      }
      if (document.getElementById("google-maps-script")) {
        return;
      }
      const script = document.createElement("script");
      script.id = "google-maps-script";
      script.src = `https://maps.googleapis.com/maps/api/js?key=${apiKey}&libraries=places&v=weekly`;
      script.async = true;
      script.onload = () => resolve();
      script.onerror = () => reject();
      document.body.appendChild(script);
    });
  };
  const canContinue = useMemo(() => {
    if (step === 0) {
      return !!values.name && !!values.slug;
    }
    if (step === 1) {
      return !!values.whatsapp_business_number;
    }
    return true;
  }, [step, values]);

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

  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 2000);
    return () => window.clearTimeout(timer);
  }, [toast]);

  useEffect(() => {
    if (!copied) return;
    const timer = window.setTimeout(() => setCopied(false), 1500);
    return () => window.clearTimeout(timer);
  }, [copied]);

  useEffect(() => {
    const handler = (event: MessageEvent) => {
      if (waAllowedOrigins.length > 0 && !waAllowedOrigins.includes(event.origin)) {
        return;
      }
      if (!event?.data || typeof event.data !== "object") return;
      const data = event.data as {
        phone_number_id?: string | number;
        waba_id?: string | number;
        phoneNumberId?: string | number;
        wabaId?: string | number;
      };
      const phoneId = data.phone_number_id ?? data.phoneNumberId;
      const wabaId = data.waba_id ?? data.wabaId;
      if (!phoneId || !wabaId) return;

      setValue("whatsapp_phone_id", String(phoneId), { shouldDirty: true });
      setValue("whatsapp_waba_id", String(wabaId), { shouldDirty: true });
      setWaConnected(true);
      setWaConnecting(false);
      setWaError(null);
      setToast({ type: "success", text: "WhatsApp verbunden." });
      waWindowRef.current?.close();
    };

    window.addEventListener("message", handler);
    return () => window.removeEventListener("message", handler);
  }, [setValue, waAllowedOrigins]);

  useEffect(() => {
    if (step !== 1) {
      setShowAutoReplyHint(false);
      return;
    }
    const timer = window.setTimeout(() => setShowAutoReplyHint(true), 120);
    return () => window.clearTimeout(timer);
  }, [step]);

  useEffect(() => {
    register("address_location");
    register("consent_admin_accepted");
  }, [register]);

  useEffect(() => {
    const apiKey = import.meta.env.VITE_GOOGLE_MAPS_API_KEY;
    if (!apiKey || step !== 0) return;
    if (!addressRef.current || autocompleteRef.current) return;

    loadGoogleMaps(apiKey)
      .then(() => {
        if (!window.google?.maps?.places || !addressRef.current) return;
        const autocomplete = new window.google.maps.places.Autocomplete(addressRef.current, {
          fields: ["formatted_address", "geometry"],
          types: ["address"],
        });
        autocomplete.addListener("place_changed", () => {
          const place = autocomplete.getPlace();
          if (place?.formatted_address) {
            setValue("address", place.formatted_address, { shouldDirty: true });
          }
          if (place?.geometry?.location) {
            setValue(
              "address_location",
              {
                lat: place.geometry.location.lat(),
                lng: place.geometry.location.lng(),
              },
              { shouldDirty: true },
            );
          }
        });
        autocompleteRef.current = autocomplete;
      })
      .catch(() => {
        // no-op: manual address entry still works
      });
  }, [setValue, step]);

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

  const autoReplyMessage = `Wir haben gerade sehr viel zu tun.\nBitte bestelle hier: <MENU_LINK>\nOder ruf uns an: <PHONE>`;
  const handleCopyAutoReply = async () => {
    try {
      await navigator.clipboard.writeText(autoReplyMessage);
      setToast({ type: "success", text: "Auto‑Antwort kopiert." });
      setCopied(true);
    } catch {
      setToast({ type: "error", text: "Kopieren fehlgeschlagen." });
    }
  };

  const handleWhatsappConnect = () => {
    const signupUrl = import.meta.env.VITE_WHATSAPP_EMBEDDED_SIGNUP_URL;
    setWaError(null);

    if (metaAppId && wabaConfigId) {
      setWaConnecting(true);
      const sdkLoaded = new Promise<void>((resolve, reject) => {
        if (window.FB) {
          resolve();
          return;
        }
        if (document.getElementById("facebook-jssdk")) {
          return;
        }
        window.fbAsyncInit = () => {
          window.FB?.init({
            appId: metaAppId,
            xfbml: false,
            version: metaSdkVersion,
          });
          resolve();
        };
        const script = document.createElement("script");
        script.id = "facebook-jssdk";
        script.src = "https://connect.facebook.net/en_US/sdk.js";
        script.async = true;
        script.defer = true;
        script.onerror = () => reject(new Error("Meta SDK konnte nicht geladen werden."));
        document.body.appendChild(script);
      });

      sdkLoaded
        .then(() => {
          window.FB?.login(
            (response: any) => {
              setWaConnecting(false);
              if (!response?.authResponse) {
                setWaError("WhatsApp Verbindung abgebrochen oder nicht autorisiert.");
              }
            },
            {
              config_id: wabaConfigId,
              response_type: "code",
              override_default_response_type: true,
            },
          );
        })
        .catch((err) => {
          setWaConnecting(false);
          setWaError(err?.message || "Meta SDK konnte nicht geladen werden.");
        });
      return;
    }

    if (!signupUrl) {
      setWaError("Embedded Signup URL fehlt. Bitte in den Einstellungen setzen.");
      return;
    }

    waWindowRef.current = window.open(
      signupUrl,
      "whatsapp-embedded-signup",
      "width=720,height=820,noopener,noreferrer",
    );
    if (!waWindowRef.current) {
      setWaError("Popup wurde blockiert. Bitte Popups erlauben.");
    }
  };

  const addressField = register("address");

  return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center p-4">
      {toast ? (
        <div
          className={`fixed bottom-6 right-6 z-50 rounded-xl px-4 py-3 text-sm shadow-lg ${
            toast.type === "success" ? "bg-emerald-600 text-white" : "bg-rose-600 text-white"
          }`}
        >
          {toast.text}
        </div>
      ) : null}
      <Card className="w-full max-w-2xl shadow-lg">
        <CardHeader>
          <CardTitle className="text-2xl text-center">Willkommen bei Helpo! 👋</CardTitle>
          <p className="text-center text-slate-500">Richte dein Geschäft in weniger als 15 Minuten ein.</p>
          <div className="mt-4 flex items-center justify-center gap-2 text-xs text-slate-400">
            {steps.map((label, idx) => (
              <span
                key={label}
                className={`rounded-full px-2 py-1 border ${
                  idx === step
                    ? "border-[color:var(--accent-500)] bg-[color:var(--accent-50)] text-[color:var(--accent-700)]"
                    : "border-slate-200"
                }`}
              >
                {label}
              </span>
            ))}
          </div>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit((d) => registerMutation.mutate(d))} className="space-y-6">
            {step === 0 ? (
              <>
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
                      gethelpo.ai/
                    </span>
                    <Input
                      {...register("slug", { required: true })}
                      className="rounded-l-none"
                      placeholder="alis-gemuese-kebab"
                    />
                  </div>
                  <p className="text-xs text-slate-500">Nur Kleinbuchstaben, Zahlen und Bindestrich.</p>
                </div>

                <div className="space-y-2">
                  <label className="text-sm font-bold">Adresse (optional)</label>
                  <Input
                    {...addressField}
                    ref={(el) => {
                      addressField.ref(el);
                      addressRef.current = el;
                    }}
                    onChange={(e) => {
                      addressField.onChange(e);
                      setValue("address_location", null, { shouldDirty: true });
                    }}
                    placeholder="Straße, PLZ, Stadt"
                  />
                  <p className="text-xs text-slate-500">Wird automatisch vervollständigt.</p>
                </div>
              </>
            ) : null}

            {step === 1 ? (
              <>
                <div className="space-y-2">
                  <label className="text-sm font-bold">WhatsApp Business Nummer</label>
                  <Input
                    {...register("whatsapp_business_number", { required: true })}
                    placeholder="+49 151 23456789"
                  />
                  <p className="text-xs text-slate-500">E.164 Format empfohlen.</p>
                </div>

                <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 space-y-3">
                  <div>
                    <p className="text-sm font-semibold text-slate-900">
                      Verbinde dein WhatsApp Business in 60 Sekunden
                    </p>
                    <p className="text-xs text-slate-500">
                      Wir verbinden dein WhatsApp automatisch per Meta Embedded Signup. Keine IDs nötig.
                    </p>
                  </div>
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                    <div className="text-xs text-slate-600">
                      Status:{" "}
                      <span className={waConnected ? "font-semibold text-emerald-600" : "font-semibold text-slate-500"}>
                        {waConnected ? "Verbunden" : "Nicht verbunden"}
                      </span>
                    </div>
                    <Button type="button" variant="secondary" onClick={handleWhatsappConnect} disabled={waConnecting}>
                      {waConnecting ? "Verbinde..." : "WhatsApp verbinden"}
                    </Button>
                  </div>
                  <p className="text-[11px] text-slate-500">
                    Falls die Verbindung abbricht, hilft dir unser Support beim manuellen Setup.
                  </p>
                  {waError ? <p className="text-xs text-rose-600">{waError}</p> : null}
                </div>
                {showManualWaba ? (
                  <div className="rounded-xl border border-dashed border-slate-300 bg-white p-4 space-y-3">
                    <div>
                      <p className="text-sm font-semibold text-slate-900">Dev: Manuelle WABA IDs</p>
                      <p className="text-xs text-slate-500">Nur für lokale Tests. Wird in Produktion ausgeblendet.</p>
                    </div>
                    <div className="grid gap-3 md:grid-cols-2">
                      <div className="space-y-1">
                        <label className="text-xs font-semibold text-slate-600">Phone Number ID</label>
                        <Input {...register("whatsapp_phone_id")} placeholder="z.B. 123456789012345" />
                      </div>
                      <div className="space-y-1">
                        <label className="text-xs font-semibold text-slate-600">WABA ID</label>
                        <Input {...register("whatsapp_waba_id")} placeholder="z.B. 987654321098765" />
                      </div>
                    </div>
                  </div>
                ) : null}

                <div
                  className={`rounded-xl border border-slate-200 bg-white p-4 transition-all duration-500 ease-out ${
                    showAutoReplyHint ? "opacity-100 translate-y-0" : "opacity-0 translate-y-2"
                  }`}
                >
                  <div className="flex items-start justify-between gap-4">
                    <div>
                      <p className="text-sm font-semibold text-slate-900">Auto‑Antwort aktivieren (sehr wichtig)</p>
                      <p className="text-xs text-slate-500 mt-1">
                        Die WhatsApp Business App muss die Auto‑Antwort direkt in der App aktiv haben. Das schützt dich,
                        falls Helpo einmal ausfällt.
                      </p>
                    </div>
                    <span className="rounded-full bg-[color:var(--accent-50)] px-2 py-1 text-[10px] font-semibold text-[color:var(--accent-700)]">
                      2 Minuten
                    </span>
                  </div>
                  <ol className="mt-3 space-y-2 text-xs text-slate-600">
                    <li>1. Öffne WhatsApp Business → Tools → Abwesenheitsnotiz.</li>
                    <li>2. Aktiviere “Immer senden” oder “Außerhalb der Öffnungszeiten”.</li>
                    <li>3. Füge den Text unten ein und speichere.</li>
                  </ol>
                  <div className="mt-3 rounded-lg bg-slate-50 p-3 text-xs text-slate-700 whitespace-pre-line">
                    {autoReplyMessage}
                  </div>
                  <div className="mt-3 flex items-center gap-2">
                    <Button
                      type="button"
                      size="sm"
                      variant="primary"
                      onClick={handleCopyAutoReply}
                      className={copied ? "bg-emerald-600 hover:bg-emerald-700" : undefined}
                    >
                      {copied ? (
                        <>
                          <Check className="mr-2 h-4 w-4" />
                          Kopiert
                        </>
                      ) : (
                        "Text kopieren"
                      )}
                    </Button>
                    <span className="text-[11px] text-slate-400">
                      Ersetze &lt;MENU_LINK&gt; und &lt;PHONE&gt;.
                    </span>
                  </div>
                </div>

                <div className="space-y-2">
                  <label className="text-sm font-bold">Öffnungszeiten</label>
                  <Input {...register("opening_hours")} placeholder="Mo-So: 12:00 - 22:00" />
                </div>

                <div className="space-y-2">
                  <label className="text-sm font-bold">Sprache</label>
                  <div className="flex gap-2">
                    {[
                      { id: "de", label: "Deutsch" },
                      { id: "id", label: "Bahasa" },
                    ].map((option) => (
                      <button
                        type="button"
                        key={option.id}
                        onClick={() => setValue("locale", option.id)}
                        className={`rounded-full border px-3 py-1 text-xs font-semibold ${
                          values.locale === option.id
                            ? "border-[color:var(--accent-500)] bg-[color:var(--accent-50)] text-[color:var(--accent-700)]"
                            : "border-slate-200 text-slate-600"
                        }`}
                      >
                        {option.label}
                      </button>
                    ))}
                  </div>
                </div>
              </>
            ) : null}

            {step === 2 ? (
              <>
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                  <p className="text-sm font-semibold text-slate-900">Welche Aufgaben sollen wir übernehmen?</p>
                  <p className="text-xs text-slate-500 mt-1">Du kannst das später anpassen.</p>
                </div>
                <div className="space-y-3">
                  <label className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
                    <div>
                      <p className="text-sm font-semibold text-slate-900">Termine & Anfragen</p>
                      <p className="text-xs text-slate-500">Reservierungen oder Terminwünsche automatisch erfassen.</p>
                    </div>
                    <Checkbox
                      checked={values.capabilities?.appointments ?? true}
                      onCheckedChange={(checked) =>
                        setValue("capabilities.appointments", Boolean(checked))
                      }
                    />
                  </label>
                  <label className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
                    <div>
                      <p className="text-sm font-semibold text-slate-900">Handover an Team</p>
                      <p className="text-xs text-slate-500">Weiterleitung an Mitarbeiter bei Bedarf.</p>
                    </div>
                    <Checkbox
                      checked={values.capabilities?.handover ?? true}
                      onCheckedChange={(checked) => setValue("capabilities.handover", Boolean(checked))}
                    />
                  </label>
                </div>
              </>
            ) : null}

            {step === 3 ? (
              <>
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 space-y-2 text-sm">
                  <div className="flex items-center justify-between">
                    <span>Business</span>
                    <span className="font-semibold">{values.name || "—"}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span>WhatsApp</span>
                    <span className="font-semibold">{values.whatsapp_business_number || "—"}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span>Öffnungszeiten</span>
                    <span className="font-semibold">{values.opening_hours || "—"}</span>
                  </div>
                </div>
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 space-y-3 text-sm">
                  <p className="font-semibold text-slate-900">Datenschutz & Einwilligung</p>
                  <div>
                    <label className="block text-xs font-semibold uppercase text-slate-500 mb-1">
                      Datenschutz-URL (optional)
                    </label>
                    <Input {...register("consent_policy_url")} placeholder="https://deine-domain.de/datenschutz" />
                    <p className="text-[11px] text-slate-500 mt-1">
                      Link wird der Kundschaft beim Opt-in angezeigt.
                    </p>
                  </div>
                  <div>
                    <label className="block text-xs font-semibold uppercase text-slate-500 mb-1">Version (optional)</label>
                    <Input {...register("consent_policy_version")} placeholder="v1" />
                  </div>
                  <label className="flex items-start gap-2 text-sm">
                    <Checkbox
                      checked={consentAccepted}
                      onCheckedChange={(checked) => setValue("consent_admin_accepted", Boolean(checked))}
                    />
                    <span className="text-slate-700">
                      Ich bestätige, dass ich Kund:innen über die Verarbeitung via WhatsApp sowie den Einsatz von KI
                      (Text, Sprache, Bilder) informiere und eine Einwilligung einhole.
                    </span>
                  </label>
                  {!consentAccepted ? (
                    <p className="text-[11px] text-rose-600">
                      Bitte bestätige die Einwilligung, damit die Plattform genutzt werden kann.
                    </p>
                  ) : null}
                </div>
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600">
                  Nach der Einrichtung kannst du Demo‑Chats testen und Add‑ons aktivieren.
                </div>
              </>
            ) : null}

            <div className="flex items-center justify-between pt-2">
              <Button
                type="button"
                variant="secondary"
                disabled={step === 0}
                onClick={() => setStep((prev) => Math.max(0, prev - 1))}
              >
                Zurück
              </Button>
              {isLastStep ? (
                <Button
                  className="min-w-[200px]"
                  size="lg"
                  variant="primary"
                  disabled={registerMutation.isPending || !consentAccepted}
                >
                  {registerMutation.isPending ? "Richte ein..." : "Jetzt starten 🚀"}
                </Button>
              ) : (
                <Button
                  type="button"
                  className="min-w-[200px]"
                  size="lg"
                  variant="primary"
                  onClick={() => setStep((prev) => Math.min(steps.length - 1, prev + 1))}
                  disabled={!canContinue}
                >
                  Weiter
                </Button>
              )}
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
};
