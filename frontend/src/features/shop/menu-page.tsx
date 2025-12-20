import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { ArrowRight, CheckCircle2, MapPin, Minus, Plus, ShoppingBag } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";

type ShopItem = {
  id: number;
  name: string;
  description?: string | null;
  price_cents: number;
  image_url?: string | null;
  category: string;
  number?: number | null;
};

type ShopResponse = {
  tenant_id: string;
  name: string;
  menu: ShopItem[];
  categories: string[];
  is_open: boolean;
  whatsapp_number?: string | null;
  address_imprint?: string | null;
  opening_hours?: string | null;
  lat?: number | null;
  lng?: number | null;
  delivery_radius_km?: number | null;
  minimum_order_cents?: number | null;
  delivery_fee_cents?: number | null;
  service_fee_cents?: number | null;
};

type CartItem = {
  id: number;
  name: string;
  price_cents: number;
  quantity: number;
  notes?: string;
};

type CheckoutStep = "ADDRESS" | "TIME" | "PAYMENT";

const formatPrice = (cents: number) => `${(cents / 100).toFixed(2)}€`;
const toRad = (value: number) => (value * Math.PI) / 180;
const distanceKm = (a: { lat: number; lng: number }, b: { lat: number; lng: number }) => {
  const R = 6371;
  const dLat = toRad(b.lat - a.lat);
  const dLng = toRad(b.lng - a.lng);
  const lat1 = toRad(a.lat);
  const lat2 = toRad(b.lat);
  const h =
    Math.sin(dLat / 2) ** 2 +
    Math.sin(dLng / 2) ** 2 * Math.cos(lat1) * Math.cos(lat2);
  return 2 * R * Math.asin(Math.sqrt(h));
};

declare global {
  interface Window {
    google?: any;
  }
}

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

export const MenuPage = () => {
  const { tenantId = "" } = useParams();
  const [searchParams] = useSearchParams();
  const phone = searchParams.get("phone") || undefined;
  const [shop, setShop] = useState<ShopResponse | null>(null);
  const [cart, setCart] = useState<CartItem[]>([]);
  const [activeCategory, setActiveCategory] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isCheckoutOpen, setIsCheckoutOpen] = useState(false);
  const [checkoutStep, setCheckoutStep] = useState<CheckoutStep>("ADDRESS");
  const [address, setAddress] = useState("");
  const [customerName, setCustomerName] = useState("");
  const [requestedTime, setRequestedTime] = useState("Sofort");
  const [paymentMethod, setPaymentMethod] = useState<"CASH" | "ONLINE">("CASH");
  const [orderType, setOrderType] = useState<"DELIVERY" | "PICKUP">("DELIVERY");
  const [notes, setNotes] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitResult, setSubmitResult] = useState<{ orderId: string; waLink?: string | null } | null>(null);
  const [isCartOpen, setIsCartOpen] = useState(false);
  const [addressLocation, setAddressLocation] = useState<{ lat: number; lng: number } | null>(null);
  const addressRef = useRef<HTMLInputElement | null>(null);
  const autocompleteRef = useRef<any>(null);
  const placeElementRef = useRef<any>(null);
  const placeMountRef = useRef<HTMLDivElement | null>(null);
  const [mapsReady, setMapsReady] = useState(false);
  const [mapsError, setMapsError] = useState(false);
  const [usePlaceElement, setUsePlaceElement] = useState(false);
  const shopStyle = {
    fontFamily: "var(--shop-font-body)",
    ["--shop-font-display" as any]: '"Fraunces", serif',
    ["--shop-font-body" as any]: '"DM Sans", sans-serif',
  } as CSSProperties;

  useEffect(() => {
    const fetchData = async () => {
      try {
        const response = await api.get<ShopResponse>(`/api/shop/${tenantId}`);
        setShop(response.data);
        setActiveCategory(response.data.categories[0] || null);
      } catch (err: any) {
        setError("Speisekarte konnte nicht geladen werden.");
      } finally {
        setIsLoading(false);
      }
    };
    if (tenantId) fetchData();
  }, [tenantId]);

  useEffect(() => {
    const fontHref =
      "https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;700&family=Fraunces:wght@500;700&display=swap";
    if (document.querySelector(`link[href="${fontHref}"]`)) return;
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = fontHref;
    document.head.appendChild(link);
  }, []);

  useEffect(() => {
    const apiKey = import.meta.env.VITE_GOOGLE_MAPS_API_KEY;
    if (!apiKey) {
      setMapsError(true);
      return;
    }
    if (!isCheckoutOpen || checkoutStep !== "ADDRESS" || orderType !== "DELIVERY") return;

    const initAutocomplete = () => {
      if (!window.google?.maps?.places) return;
      if (window.google.maps.places.PlaceAutocompleteElement && placeMountRef.current) {
        if (!placeElementRef.current) {
          const element = new window.google.maps.places.PlaceAutocompleteElement({
            componentRestrictions: { country: ["de"] },
          });
          element.setAttribute("placeholder", "Adresse eingeben");
          element.style.display = "block";
          element.style.width = "100%";
          element.style.minHeight = "44px";
          element.style.backgroundColor = "#ffffff";
          element.style.color = "#0f172a";
          element.style.border = "1px solid #e5d8c8";
          element.style.borderRadius = "12px";
          element.style.padding = "8px 12px";
          element.style.setProperty("--gmp-place-autocomplete-input-text-color", "#0f172a");
          element.style.setProperty("--gmp-place-autocomplete-input-background-color", "#ffffff");
          element.style.setProperty("--gmp-place-autocomplete-input-placeholder-color", "#94a3b8");
          element.style.setProperty("--gmp-place-autocomplete-input-border-color", "#e5d8c8");
          element.addEventListener("gmp-placeselect", async (event: any) => {
            const place = event.place;
            if (place?.fetchFields) {
              await place.fetchFields({ fields: ["formattedAddress", "location"] });
            }
            if (place?.formattedAddress) {
              setAddress(place.formattedAddress);
            }
            if (place?.location) {
              setAddressLocation({ lat: place.location.lat(), lng: place.location.lng() });
            }
          });
          element.addEventListener("input", (event: any) => {
            const value = event?.target?.value ?? element.value;
            if (typeof value === "string") {
              setAddress(value);
            }
            setAddressLocation(null);
          });
          placeMountRef.current.innerHTML = "";
          placeMountRef.current.appendChild(element);
          placeElementRef.current = element;
        }
        setUsePlaceElement(true);
        setMapsReady(true);
        return;
      }
      if (addressRef.current && !autocompleteRef.current) {
        const autocomplete = new window.google.maps.places.Autocomplete(addressRef.current, {
          fields: ["formatted_address"],
          types: ["address"],
        });
          autocomplete.addListener("place_changed", () => {
            const place = autocomplete.getPlace();
            if (place?.formatted_address) {
              setAddress(place.formatted_address);
            }
            if (place?.geometry?.location) {
              setAddressLocation({
                lat: place.geometry.location.lat(),
                lng: place.geometry.location.lng(),
              });
            }
          });
        autocompleteRef.current = autocomplete;
        setMapsReady(true);
        setUsePlaceElement(false);
      }
    };

    loadGoogleMaps(apiKey)
      .then(() => {
        if (!placeMountRef.current && !addressRef.current) {
          setTimeout(initAutocomplete, 50);
          return;
        }
        initAutocomplete();
      })
      .catch(() => {
        setMapsError(true);
      });
  }, [isCheckoutOpen, checkoutStep, orderType]);

  const groupedMenu = useMemo(() => {
    if (!shop) return {};
    return shop.menu.reduce<Record<string, ShopItem[]>>((acc, item) => {
      const key = item.category || "Allgemein";
      acc[key] = acc[key] || [];
      acc[key].push(item);
      return acc;
    }, {});
  }, [shop]);

  const cartTotal = useMemo(
    () => cart.reduce((sum, item) => sum + item.price_cents * item.quantity, 0),
    [cart],
  );
  const deliveryFee = useMemo(() => {
    if (!shop || orderType !== "DELIVERY") return 0;
    return shop.delivery_fee_cents || 0;
  }, [shop, orderType]);
  const serviceFee = useMemo(() => (shop?.service_fee_cents ? shop.service_fee_cents : 0), [shop]);
  const minimumOrder = useMemo(() => {
    if (!shop || orderType !== "DELIVERY") return 0;
    return shop.minimum_order_cents || 0;
  }, [shop, orderType]);
  const meetsMinimum = minimumOrder ? cartTotal >= minimumOrder : true;
  const totalWithFees = cartTotal + deliveryFee + serviceFee;

  const deliveryCheck = useMemo(() => {
    if (orderType !== "DELIVERY") return { ok: true, message: "" };
    if (!shop?.lat || !shop?.lng || !shop?.delivery_radius_km) return { ok: true, message: "" };
    if (!addressLocation) {
      return { ok: false, message: "Bitte eine Adresse aus der Vorschlagsliste wählen." };
    }
    const km = distanceKm(addressLocation, { lat: shop.lat, lng: shop.lng });
    if (km > shop.delivery_radius_km) {
      return {
        ok: false,
        message: `Außerhalb des Liefergebiets (${shop.delivery_radius_km} km).`,
      };
    }
    return { ok: true, message: "" };
  }, [orderType, shop, addressLocation]);

  const mapUrl = useMemo(() => {
    if (!shop?.lat || !shop?.lng) return null;
    const apiKey = import.meta.env.VITE_GOOGLE_MAPS_API_KEY;
    if (!apiKey) return null;
    return `https://maps.googleapis.com/maps/api/staticmap?center=${shop.lat},${shop.lng}&zoom=15&size=600x320&scale=2&markers=color:red%7C${shop.lat},${shop.lng}&key=${apiKey}`;
  }, [shop]);

  const updateCart = (item: ShopItem | CartItem, delta: number) => {
    setCart((prev) => {
      const existing = prev.find((entry) => entry.id === item.id);
      if (!existing && delta < 0) return prev;
      if (!existing) {
        return [...prev, { id: item.id, name: item.name, price_cents: item.price_cents, quantity: 1 }];
      }
      const nextQty = existing.quantity + delta;
      if (nextQty <= 0) {
        return prev.filter((entry) => entry.id !== item.id);
      }
      return prev.map((entry) => (entry.id === item.id ? { ...entry, quantity: nextQty } : entry));
    });
  };

  const setItemNotes = (item: CartItem, value: string) => {
    setCart((prev) => prev.map((entry) => (entry.id === item.id ? { ...entry, notes: value } : entry)));
  };

  const handleCheckout = () => {
    if (!cart.length) {
      setError("Dein Warenkorb ist leer.");
      return;
    }
    setIsCheckoutOpen(true);
    setCheckoutStep("ADDRESS");
  };

  const submitCashOrder = async () => {
    try {
      setIsSubmitting(true);
      const response = await api.post("/api/shop/submit", {
        tenant_id: tenantId,
        phone,
        customer_name: customerName,
        items: cart.map((item) => ({ id: item.id, quantity: item.quantity, notes: item.notes })),
        address,
        note: notes,
        order_type: orderType,
        requested_time: requestedTime,
        payment_method: "CASH",
      });
      let waLink = response.data?.wa_link;
      setIsCheckoutOpen(false);
      setCart([]);
      setSubmitResult({ orderId: response.data?.order_id || "—", waLink });
    } catch (err: any) {
      if (err?.response?.data?.detail === "Minimum order not reached") {
        setError("Mindestbestellwert nicht erreicht.");
      } else {
        setError("Bestellung konnte nicht vorbereitet werden.");
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const submitOnlineOrder = async () => {
    try {
      setIsSubmitting(true);
      const response = await api.post("/api/shop/checkout", {
        tenant_id: tenantId,
        phone,
        customer_name: customerName,
        items: cart.map((item) => ({ id: item.id, quantity: item.quantity, notes: item.notes })),
        address,
        note: notes,
        order_type: orderType,
        requested_time: requestedTime,
        payment_method: "ONLINE",
      });
      const url = response.data?.checkout_url;
      if (url) {
        window.location.href = url;
      }
    } catch (err: any) {
      if (err?.response?.data?.detail === "Minimum order not reached") {
        setError("Mindestbestellwert nicht erreicht.");
      } else {
        setError("Online-Zahlung ist aktuell nicht verfügbar.");
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  if (isLoading) {
    return <div className="min-h-screen flex items-center justify-center text-slate-500">Lade Menü…</div>;
  }

  if (!shop) {
    return <div className="min-h-screen flex items-center justify-center text-slate-500">Keine Speisekarte gefunden.</div>;
  }

  return (
    <div className="min-h-screen bg-[#f6f1ea] text-slate-900" style={shopStyle}>
      <style>
        {`
          gmp-place-autocomplete {
            --gmp-place-autocomplete-input-text-color: #0f172a;
            --gmp-place-autocomplete-input-background-color: #ffffff;
            --gmp-place-autocomplete-input-placeholder-color: #94a3b8;
            --gmp-place-autocomplete-input-border-color: #e5d8c8;
            display: block;
          }
          gmp-place-autocomplete::part(input) {
            color: #0f172a;
            background: #ffffff;
          }
        `}
      </style>
      <div className="sticky top-0 z-20 bg-[#f6f1ea] border-b border-[#e5d8c8]">
        <div className="max-w-5xl mx-auto px-4 py-4 flex items-center justify-between">
          <div>
            <p className="text-2xl font-bold tracking-tight" style={{ fontFamily: "var(--shop-font-display)" }}>
              {shop.name}
            </p>
            <p className="text-xs uppercase tracking-[0.2em] text-[#8c6b4f]">Mini-Katalog</p>
          </div>
          <div className="flex items-center gap-3">
            <button
              type="button"
              className="relative flex h-10 w-10 items-center justify-center rounded-full border border-[#e5d8c8] bg-white"
              onClick={() => setIsCartOpen(true)}
              aria-label="Warenkorb öffnen"
            >
              <ShoppingBag className="w-4 h-4 text-[#2f1b12]" />
              {cart.length ? (
                <span className="absolute -top-1 -right-1 flex h-5 min-w-[1.25rem] items-center justify-center rounded-full bg-[#2f1b12] px-1 text-[10px] font-semibold text-white">
                  {cart.length}
                </span>
              ) : null}
            </button>
            <span
              className={cn(
                "px-3 py-1 rounded-full text-xs font-semibold",
                shop.is_open ? "bg-emerald-100 text-emerald-700" : "bg-rose-100 text-rose-700",
              )}
            >
              {shop.is_open ? "Geöffnet" : "Geschlossen"}
            </span>
          </div>
        </div>
        <div className="max-w-5xl mx-auto px-4 pb-4 flex gap-2 overflow-x-auto">
          {shop.categories.map((category) => (
            <button
              key={category}
              onClick={() => setActiveCategory(category)}
              className={cn(
                "px-4 py-2 rounded-full border text-sm whitespace-nowrap",
                activeCategory === category
                  ? "bg-[#2f1b12] text-white border-[#2f1b12]"
                  : "bg-white border-[#e5d8c8] text-[#2f1b12]",
              )}
            >
              {category}
            </button>
          ))}
        </div>
      </div>

      <main className="max-w-5xl mx-auto px-4 pb-28">
        {error ? <p className="text-sm text-rose-600 mt-4">{error}</p> : null}
        <div className="grid gap-4 mt-6">
          {(activeCategory ? groupedMenu[activeCategory] : shop.menu || []).map((item) => {
            const cartItem = cart.find((entry) => entry.id === item.id);
            return (
              <Card key={item.id} className="border-[#e5d8c8] bg-white shadow-sm">
                <div className="p-4 flex gap-4">
                  <div className="w-20 h-20 bg-[#f6f1ea] rounded-xl flex items-center justify-center">
                    {item.image_url ? (
                      <img src={item.image_url} alt={item.name} className="w-full h-full object-cover rounded-xl" />
                    ) : (
                      <span className="text-2xl">🍽️</span>
                    )}
                  </div>
                  <div className="flex-1">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="flex items-center gap-2">
                          {item.number ? (
                            <span className="text-[11px] font-semibold rounded-full border border-[#e5d8c8] px-2 py-0.5 text-[#8c6b4f]">
                              {item.number}
                            </span>
                          ) : null}
                          <p className="text-lg font-semibold" style={{ fontFamily: "var(--shop-font-display)" }}>
                            {item.name}
                          </p>
                        </div>
                        {item.description ? (
                          <p className="text-sm text-slate-500 mt-1">{item.description}</p>
                        ) : null}
                      </div>
                      <p className="text-sm font-semibold text-[#2f1b12]">{formatPrice(item.price_cents)}</p>
                    </div>
                    <div className="mt-3 flex items-center gap-3">
                      <Button variant="outline" size="icon" onClick={() => updateCart(item, -1)}>
                        <Minus className="w-4 h-4" />
                      </Button>
                      <span className="text-sm font-semibold">{cartItem?.quantity || 0}</span>
                      <Button variant="outline" size="icon" onClick={() => updateCart(item, 1)}>
                        <Plus className="w-4 h-4" />
                      </Button>
                    </div>
                    {cartItem ? (
                      <div className="mt-3">
                        <Textarea
                          value={cartItem.notes || ""}
                          onChange={(e) => setItemNotes(cartItem, e.target.value)}
                          className="text-xs"
                          placeholder="Notiz (z. B. ohne Zwiebeln)"
                        />
                      </div>
                    ) : null}
                  </div>
                </div>
              </Card>
            );
          })}
        </div>
      </main>

      <div className="fixed bottom-4 left-0 right-0 px-4">
        <div className="max-w-5xl mx-auto">
          <div className="bg-[#2f1b12] text-white rounded-2xl px-4 py-3 flex items-center justify-between shadow-lg">
            <button className="flex items-center gap-3" onClick={() => setIsCartOpen(true)}>
              <ShoppingBag className="w-5 h-5" />
              <span className="text-sm font-semibold">
                {cart.length} Artikel • {formatPrice(cartTotal)}
              </span>
            </button>
            <Button
              className="bg-emerald-400 text-slate-900 hover:bg-emerald-300"
              onClick={handleCheckout}
              disabled={!cart.length}
            >
              Zur Kasse
              <ArrowRight className="w-4 h-4 ml-2" />
            </Button>
          </div>
        </div>
      </div>

      {isCheckoutOpen ? (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center px-4 z-30">
          <div className="bg-white w-full max-w-lg rounded-3xl p-6 shadow-xl">
            <div className="flex items-center justify-between">
              <p className="text-xl font-semibold">Zur Kasse</p>
              <Button variant="ghost" onClick={() => setIsCheckoutOpen(false)}>
                Schließen
              </Button>
            </div>

            <div className="mt-6 space-y-4">
              {error ? <p className="text-sm text-rose-600">{error}</p> : null}
              <div className="space-y-3">
                <div className="flex items-center gap-2 text-xs font-semibold text-[#8c6b4f]">
                  {(["ADDRESS", "TIME", "PAYMENT", "SUMMARY"] as CheckoutStep[]).map((step, idx) => (
                    <div key={step} className="flex flex-1 items-center">
                      <div
                        className={cn(
                          "flex h-7 w-7 items-center justify-center rounded-full border",
                          checkoutStep === step
                            ? "border-[#2f1b12] bg-[#2f1b12] text-white"
                            : "border-[#e5d8c8] bg-white text-[#8c6b4f]",
                        )}
                      >
                        {idx + 1}
                      </div>
                      {idx < 3 ? <div className="mx-2 h-px flex-1 bg-[#e5d8c8]" /> : null}
                    </div>
                  ))}
                </div>
                <div className="grid grid-cols-4 text-center text-[11px] font-semibold text-[#8c6b4f]">
                  <span className={checkoutStep === "ADDRESS" ? "text-[#2f1b12]" : ""}>Adresse</span>
                  <span className={checkoutStep === "TIME" ? "text-[#2f1b12]" : ""}>Zeit</span>
                  <span className={checkoutStep === "PAYMENT" ? "text-[#2f1b12]" : ""}>Zahlung</span>
                  <span className={checkoutStep === "SUMMARY" ? "text-[#2f1b12]" : ""}>Zusammenfassung</span>
                </div>
                <p className="text-xs text-slate-500">
                  {checkoutStep === "ADDRESS"
                    ? "Lieferung oder Abholung wählen und Adresse bestätigen."
                    : checkoutStep === "TIME"
                    ? "Wunschzeit für die Zubereitung auswählen."
                    : checkoutStep === "PAYMENT"
                    ? "Bevorzugte Zahlungsart festlegen."
                    : "Bitte prüfe deine Bestellung vor dem Absenden."}
                </p>
                <div className="space-y-2">
                  <label className="text-xs font-semibold text-slate-500 uppercase">Name</label>
                  <Input
                    value={customerName}
                    onChange={(e) => setCustomerName(e.target.value)}
                    placeholder="Dein Name"
                  />
                </div>
              </div>

              {checkoutStep === "ADDRESS" ? (
                <div className="space-y-3">
                  <label className="text-xs font-semibold text-slate-500 uppercase">Bestellart</label>
                  <div className="grid gap-2">
                    <button
                      className={cn(
                        "px-4 py-3 rounded-xl border text-sm font-semibold",
                        orderType === "DELIVERY"
                          ? "border-emerald-400 bg-emerald-50 text-emerald-700"
                          : "border-[#e5d8c8] text-[#2f1b12]",
                      )}
                      onClick={() => setOrderType("DELIVERY")}
                    >
                      🚚 Lieferung
                    </button>
                    <button
                      className={cn(
                        "px-4 py-3 rounded-xl border text-sm font-semibold",
                        orderType === "PICKUP"
                          ? "border-emerald-400 bg-emerald-50 text-emerald-700"
                          : "border-[#e5d8c8] text-[#2f1b12]",
                      )}
                      onClick={() => setOrderType("PICKUP")}
                    >
                      🏃 Abholung
                    </button>
                  </div>
                  {orderType === "DELIVERY" ? (
                    <>
                      <label className="text-xs font-semibold text-slate-500 uppercase">Lieferadresse</label>
                      {usePlaceElement ? (
                        <div
                          ref={placeMountRef}
                          className="rounded-xl border border-[#e5d8c8] bg-white px-2 py-1 text-sm"
                        />
                      ) : (
                        <div className="relative">
                          <MapPin className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
                          <Input
                            ref={addressRef}
                            value={address}
                            onChange={(e) => setAddress(e.target.value)}
                            className="pl-9"
                            placeholder="Adresse eingeben"
                          />
                        </div>
                      )}
                      {mapsReady ? (
                        <p className="text-[11px] text-slate-500">Adresse mit Google Autocomplete.</p>
                      ) : mapsError ? (
                        <p className="text-[11px] text-slate-500">
                          Autocomplete nicht verfügbar – bitte Adresse manuell eingeben.
                        </p>
                      ) : null}
                      {!deliveryCheck.ok ? (
                        <p className="text-[11px] text-rose-600">{deliveryCheck.message}</p>
                      ) : null}
                    </>
                  ) : null}
                  <Button
                    className="w-full"
                    onClick={() => setCheckoutStep("TIME")}
                    disabled={
                      (orderType === "DELIVERY" && (!address || !deliveryCheck.ok)) || !customerName.trim()
                    }
                  >
                    Weiter
                  </Button>
                </div>
              ) : null}

              {checkoutStep === "TIME" ? (
                <div className="space-y-3">
                  <label className="text-xs font-semibold text-slate-500 uppercase">Lieferzeit</label>
                  <div className="grid gap-2">
                    {["Sofort", "In 30 Min", "In 60 Min"].map((option) => (
                      <button
                        key={option}
                        className={cn(
                          "px-4 py-3 rounded-xl border text-sm font-semibold",
                          requestedTime === option
                            ? "border-emerald-400 bg-emerald-50 text-emerald-700"
                            : "border-[#e5d8c8] text-[#2f1b12]",
                        )}
                        onClick={() => setRequestedTime(option)}
                      >
                        {option}
                      </button>
                    ))}
                  </div>
                  <Button className="w-full" onClick={() => setCheckoutStep("PAYMENT")}>
                    Weiter
                  </Button>
                </div>
              ) : null}

              {checkoutStep === "PAYMENT" ? (
                <div className="space-y-4">
                  <label className="text-xs font-semibold text-slate-500 uppercase">Zahlungsart</label>
                  <div className="grid gap-2">
                    <button
                      className={cn(
                        "px-4 py-3 rounded-xl border text-sm font-semibold",
                        paymentMethod === "CASH"
                          ? "border-emerald-400 bg-emerald-50 text-emerald-700"
                          : "border-[#e5d8c8] text-[#2f1b12]",
                      )}
                      onClick={() => setPaymentMethod("CASH")}
                    >
                      💶 Barzahlung
                    </button>
                    <button
                      className={cn(
                        "px-4 py-3 rounded-xl border text-sm font-semibold",
                        paymentMethod === "ONLINE"
                          ? "border-emerald-400 bg-emerald-50 text-emerald-700"
                          : "border-[#e5d8c8] text-[#2f1b12]",
                      )}
                      onClick={() => setPaymentMethod("ONLINE")}
                    >
                      💳 Online bezahlen
                    </button>
                  </div>
                  <div>
                    <label className="text-xs font-semibold text-slate-500 uppercase">Hinweise</label>
                    <Textarea
                      value={notes}
                      onChange={(e) => setNotes(e.target.value)}
                      className="text-xs"
                      placeholder="Hinweis für den Fahrer"
                    />
                  </div>
                  <div className="flex gap-2">
                    <Button variant="outline" className="flex-1" onClick={() => setCheckoutStep("TIME")}>
                      Zurück
                    </Button>
                    <Button
                      className="flex-1 bg-[#2f1b12] text-white"
                      onClick={() => setCheckoutStep("SUMMARY")}
                      disabled={isSubmitting || !meetsMinimum}
                    >
                      Weiter
                    </Button>
                  </div>
                  {!meetsMinimum ? (
                    <p className="text-xs text-rose-600">
                      Mindestbestellwert {formatPrice(minimumOrder)} für Lieferung nicht erreicht.
                    </p>
                  ) : null}
                </div>
              ) : null}

              {checkoutStep === "SUMMARY" ? (
                <div className="space-y-4">
                  <div className="rounded-2xl border border-[#e5d8c8] bg-[#fdfbf7] p-4 text-sm text-slate-600">
                    <p className="font-semibold text-slate-900">Warenkorb</p>
                    <div className="mt-2 space-y-2">
                      {cart.map((item) => (
                        <div key={item.id} className="flex items-start justify-between gap-3">
                          <div>
                            <p className="text-sm font-semibold text-slate-900">
                              {item.quantity}x {item.name}
                            </p>
                            {item.notes ? <p className="text-xs text-slate-500">Notiz: {item.notes}</p> : null}
                          </div>
                          <p className="text-sm font-semibold text-slate-900">
                            {formatPrice(item.price_cents * item.quantity)}
                          </p>
                        </div>
                      ))}
                    </div>
                    <div className="mt-3 space-y-1">
                      <p>
                        <span className="font-semibold text-slate-900">Zwischensumme:</span> {formatPrice(cartTotal)}
                      </p>
                      {orderType === "DELIVERY" ? (
                        <p>
                          <span className="font-semibold text-slate-900">Liefergebühr:</span> {formatPrice(deliveryFee)}
                        </p>
                      ) : null}
                      {serviceFee ? (
                        <p>
                          <span className="font-semibold text-slate-900">Servicegebühr:</span> {formatPrice(serviceFee)}
                        </p>
                      ) : null}
                      <p>
                        <span className="font-semibold text-slate-900">Gesamt:</span> {formatPrice(totalWithFees)}
                      </p>
                      <p className="text-xs text-slate-500">Preise inkl. MwSt.</p>
                    </div>
                  </div>
                  <div className="space-y-1 text-sm text-slate-600">
                    <p>
                      <span className="font-semibold text-slate-900">Name:</span> {customerName || "—"}
                    </p>
                    <p>
                      <span className="font-semibold text-slate-900">Bestellart:</span>{" "}
                      {orderType === "DELIVERY" ? "Lieferung" : "Abholung"}
                    </p>
                    {orderType === "DELIVERY" ? (
                      <p>
                        <span className="font-semibold text-slate-900">Adresse:</span> {address || "—"}
                      </p>
                    ) : null}
                    <p>
                      <span className="font-semibold text-slate-900">Zeit:</span> {requestedTime}
                    </p>
                    <p>
                      <span className="font-semibold text-slate-900">Zahlung:</span>{" "}
                      {paymentMethod === "CASH" ? "Barzahlung" : "Online"}
                    </p>
                  </div>
                  {!meetsMinimum ? (
                    <p className="text-xs text-rose-600">
                      Mindestbestellwert {formatPrice(minimumOrder)} für Lieferung nicht erreicht.
                    </p>
                  ) : null}
                  <div className="flex gap-2">
                    <Button variant="outline" className="flex-1" onClick={() => setCheckoutStep("PAYMENT")}>
                      Zurück
                    </Button>
                    <Button
                      className="flex-1 bg-[#2f1b12] text-white"
                      onClick={() => {
                        if (paymentMethod === "CASH") {
                          submitCashOrder();
                        } else {
                          submitOnlineOrder();
                        }
                      }}
                      disabled={isSubmitting || !meetsMinimum}
                    >
                      {isSubmitting ? "Bitte warten..." : paymentMethod === "CASH" ? "Bestellung senden" : "Jetzt bezahlen"}
                    </Button>
                  </div>
                </div>
              ) : null}
            </div>
          </div>
        </div>
      ) : null}

      {submitResult ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 px-4">
          <div className="w-full max-w-sm rounded-2xl bg-white p-6 text-center shadow-xl">
            <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-green-100">
              <CheckCircle2 className="h-8 w-8 text-green-600" />
            </div>
            <h3 className="text-lg font-semibold">Bestellung gesendet</h3>
            <p className="mt-2 text-sm text-[#6c5140]">
              Deine Bestellnummer ist <span className="font-semibold">{submitResult.orderId}</span>.
            </p>
            <div className="mt-6 space-y-3">
              <Button
                className="w-full bg-[#2f1b12] text-white hover:bg-[#2f1b12]/90"
                onClick={() => {
                  if (submitResult.waLink) {
                    window.location.assign(submitResult.waLink);
                  } else {
                    setError("Kein WhatsApp-Link verfügbar. Bitte kontaktiere den Betreiber.");
                  }
                }}
              >
                Zurück zu WhatsApp
              </Button>
              <Button variant="outline" className="w-full" onClick={() => setSubmitResult(null)}>
                Schließen
              </Button>
            </div>
          </div>
        </div>
      ) : null}

      {isCartOpen ? (
        <div className="fixed inset-0 bg-black/40 z-30 flex items-end justify-center">
          <div className="bg-white w-full max-w-3xl rounded-t-3xl p-6">
            <div className="flex items-center justify-between mb-4">
              <p className="text-lg font-semibold">Warenkorb</p>
              <Button variant="ghost" onClick={() => setIsCartOpen(false)}>
                Schließen
              </Button>
            </div>
            {cart.length === 0 ? (
              <p className="text-sm text-slate-500">Dein Warenkorb ist leer.</p>
            ) : (
              <div className="space-y-3">
                {cart.map((item) => (
                  <div key={item.id} className="flex items-center justify-between border-b pb-2">
                    <div>
                      <p className="text-sm font-semibold">{item.name}</p>
                      <p className="text-xs text-slate-500">{formatPrice(item.price_cents)}</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Button variant="outline" size="icon" onClick={() => updateCart(item as any, -1)}>
                        <Minus className="w-4 h-4" />
                      </Button>
                      <span className="text-sm font-semibold">{item.quantity}</span>
                      <Button variant="outline" size="icon" onClick={() => updateCart(item as any, 1)}>
                        <Plus className="w-4 h-4" />
                      </Button>
                    </div>
                  </div>
                ))}
                <div className="flex items-center justify-between text-sm font-semibold">
                  <span>Gesamt</span>
                  <span>{formatPrice(cartTotal)}</span>
                </div>
                <Button className="w-full" onClick={() => {
                  setIsCartOpen(false);
                  handleCheckout();
                }}>
                  Zur Kasse
                </Button>
              </div>
            )}
          </div>
        </div>
      ) : null}

      <footer className="mt-12 pb-20">
        <div className="max-w-5xl mx-auto px-4 grid gap-6 md:grid-cols-[1.2fr_1fr]">
          <Card className="p-5 border-[#e5d8c8]">
            <p className="text-sm font-semibold mb-2">Impressum & Kontakt</p>
            <p className="text-sm text-slate-600">
              {shop.address_imprint || "Adresse noch nicht hinterlegt."}
            </p>
            {shop.opening_hours ? (
              <p className="text-xs text-slate-500 mt-2">Öffnungszeiten: {shop.opening_hours}</p>
            ) : null}
          </Card>
          <Card className="p-5 border-[#e5d8c8]">
            <p className="text-sm font-semibold mb-2">Standort</p>
            {mapUrl ? (
              <img src={mapUrl} alt="Standort" className="rounded-xl w-full h-48 object-cover" />
            ) : (
              <div className="rounded-xl bg-[#f3e9dd] h-48 flex items-center justify-center text-xs text-slate-500">
                Standort nicht verfügbar
              </div>
            )}
          </Card>
        </div>
      </footer>
    </div>
  );
};
