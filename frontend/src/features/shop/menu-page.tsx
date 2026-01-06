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
  best_sellers?: { name: string; quantity: number; price_cents?: number; number?: number | null; image_url?: string | null }[];
  recent_orders?: { name: string; quantity: number; created_at?: string | null; image_url?: string | null }[];
  reviews?: { rating: number; comment?: string | null; created_at?: string | null }[];
  reviews_count?: number | null;
  reviews_avg?: number | null;
  ui_theme?: { primary_color?: string; accent_color?: string; font_family?: string } | null;
  appointment_mode?: string | null;
  appointment_provider_url?: string | null;
  appointment_label?: string | null;
  appointment_cta?: string | null;
  appointment_capacity?: number | null;
  appointment_slot_minutes?: number | null;
  appointment_grace_minutes?: number | null;
  payment_provider?: string | null;
  payment_online_enabled?: boolean | null;
  payment_cash_enabled?: boolean | null;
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
  const bookAppointment = searchParams.get("book") === "1";
  const [shop, setShop] = useState<ShopResponse | null>(null);
  const [cart, setCart] = useState<CartItem[]>([]);
  const [activeCategory, setActiveCategory] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [stopPolling, setStopPolling] = useState(false);
  const [isCheckoutOpen, setIsCheckoutOpen] = useState(false);
  const [isAppointmentOpen, setIsAppointmentOpen] = useState(false);
  const [checkoutStep, setCheckoutStep] = useState<CheckoutStep>("ADDRESS");
  const [address, setAddress] = useState("");
  const [customerName, setCustomerName] = useState("");
  const [requestedTime, setRequestedTime] = useState("Sofort");
  const [paymentMethod, setPaymentMethod] = useState<"CASH" | "ONLINE">("CASH");
  const [orderType, setOrderType] = useState<"DELIVERY" | "PICKUP">("DELIVERY");
  const [notes, setNotes] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitResult, setSubmitResult] = useState<{
    orderId: string;
    orderCode?: string | null;
    waLink?: string | null;
  } | null>(null);
  const [appointmentDate, setAppointmentDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [appointmentTime, setAppointmentTime] = useState<string | null>(null);
  const [appointmentName, setAppointmentName] = useState("");
  const [appointmentPhone, setAppointmentPhone] = useState("");
  const [appointmentParty, setAppointmentParty] = useState(2);
  const [appointmentNotes, setAppointmentNotes] = useState("");
  const [appointmentSlots, setAppointmentSlots] = useState<{ time: string; available: boolean }[]>([]);
  const [appointmentLoading, setAppointmentLoading] = useState(false);
  const [appointmentError, setAppointmentError] = useState<string | null>(null);
  const [appointmentResult, setAppointmentResult] = useState<{
    id: string;
    start_time: string;
  } | null>(null);
  const [countryCode, setCountryCode] = useState("+49");
  const [customerPhone, setCustomerPhone] = useState("");
  const [customTime, setCustomTime] = useState("");
  const [isCartOpen, setIsCartOpen] = useState(false);
  const [addressLocation, setAddressLocation] = useState<{ lat: number; lng: number } | null>(null);
  const addressRef = useRef<HTMLInputElement | null>(null);
  const autocompleteRef = useRef<any>(null);
  const placeElementRef = useRef<any>(null);
  const placeMountRef = useRef<HTMLDivElement | null>(null);
  const [mapsReady, setMapsReady] = useState(false);
  const [mapsError, setMapsError] = useState(false);
  const [usePlaceElement, setUsePlaceElement] = useState(false);
  const draftToken = searchParams.get("draft") || undefined;
  const themeAccent = shop?.ui_theme?.accent_color || shop?.ui_theme?.primary_color || "#2f1b12";
  const showAppointmentLink =
    shop?.appointment_mode === "LINK" && Boolean(shop?.appointment_provider_url);
  const showAppointmentInstant = shop?.appointment_mode === "INSTANT";
  const askPartySize = (shop?.appointment_capacity || 0) > 0;
  const shopStyle = {
    fontFamily: "var(--shop-font-body)",
    ["--shop-font-display" as any]: '"Fraunces", serif',
    ["--shop-font-body" as any]: '"DM Sans", sans-serif',
  } as CSSProperties;

  const formatRelativeTime = (iso?: string | null) => {
    if (!iso) return "";
    const ts = new Date(iso);
    if (Number.isNaN(ts.getTime())) return "";
    const diffMs = Date.now() - ts.getTime();
    const diffSec = Math.max(0, Math.floor(diffMs / 1000));
    if (diffSec < 60) return "gerade eben";
    const diffMin = Math.floor(diffSec / 60);
    if (diffMin < 60) return `vor ${diffMin} Min.`;
    const diffH = Math.floor(diffMin / 60);
    if (diffH < 24) return `vor ${diffH} Std.`;
    const diffD = Math.floor(diffH / 24);
    if (diffD === 1) return "vor 1 Tag";
    return `vor ${diffD} Tagen`;
  };

  const fetchAppointmentSlots = async (targetDate: string, party?: number) => {
    if (!shop) return;
    setAppointmentLoading(true);
    setAppointmentError(null);
    try {
      const params = new URLSearchParams({ date: targetDate });
      if (party) params.append("party_size", String(party));
      const res = await api.get(`/api/shop/${shop.tenant_id}/appointments/slots?${params.toString()}`);
      setAppointmentSlots(res.data?.slots || []);
      if (res.data?.slots?.length) {
        const firstAvailable = res.data.slots.find((slot: any) => slot.available);
        setAppointmentTime(firstAvailable?.time || null);
      } else {
        setAppointmentTime(null);
      }
    } catch (err) {
      setAppointmentError("Slots konnten nicht geladen werden.");
    } finally {
      setAppointmentLoading(false);
    }
  };

  const slotGroups = useMemo(() => {
    const groups: Record<string, { time: string; available: boolean }[]> = {
      Vormittag: [],
      Nachmittag: [],
      Abend: [],
    };
    appointmentSlots.forEach((slot) => {
      const [hourStr] = slot.time.split(":");
      const hour = Number(hourStr);
      if (Number.isNaN(hour)) return;
      if (hour < 12) groups.Vormittag.push(slot);
      else if (hour < 17) groups.Nachmittag.push(slot);
      else groups.Abend.push(slot);
    });
    return groups;
  }, [appointmentSlots]);

  const submitAppointment = async () => {
    if (!shop) return;
    if (appointmentLoading || appointmentResult) return;
    if (!appointmentTime) {
      setAppointmentError("Bitte eine Uhrzeit wählen.");
      return;
    }
    setAppointmentLoading(true);
    setAppointmentError(null);
    try {
      const payload = {
        customer_name: appointmentName || null,
        customer_phone: appointmentPhone || null,
        party_size: askPartySize ? appointmentParty : null,
        date: appointmentDate,
        time: appointmentTime,
        notes: appointmentNotes || null,
      };
      const res = await api.post(`/api/shop/${shop.tenant_id}/appointments/book`, payload);
      setAppointmentResult({ id: res.data?.appointment_id, start_time: res.data?.start_time });
    } catch (err: any) {
      setAppointmentError(err?.response?.data?.detail || "Buchung fehlgeschlagen.");
    } finally {
      setAppointmentLoading(false);
    }
  };

  const ProductCard = ({ item, compact = false }: { item: ShopItem; compact?: boolean }) => {
    const cartItem = cart.find((entry) => entry.id === item.id);
    const showActions = !compact;
    return (
      <Card className={cn("border-[#e5d8c8] bg-white shadow-sm", compact ? "w-[200px] flex-shrink-0" : "")}>
        <div className={cn("p-4 flex gap-3", compact ? "items-center" : "")}>
          <div className={cn("rounded-xl flex items-center justify-center bg-[#f6f1ea] overflow-hidden", compact ? "w-14 h-14" : "w-20 h-20")}>
            {item.image_url ? (
              <img src={item.image_url} alt={item.name} className="w-full h-full object-cover" />
            ) : (
              <span className="text-2xl">🍽️</span>
            )}
          </div>
          <div className="flex-1 min-w-0">
            <div className={cn("flex items-start justify-between gap-2", compact ? "items-center" : "")}>
              <div className={cn("min-w-0", compact ? "flex-1" : "")}>
                <div className={cn("flex items-center gap-2", compact ? "items-center" : "")}>
                  {item.number ? (
                    <span className="text-[11px] font-semibold rounded-full border border-[#e5d8c8] px-2 py-0.5 text-[#8c6b4f]">
                      {item.number}
                    </span>
                  ) : null}
                  <p
                    className={cn("font-semibold truncate", compact ? "text-[13px] max-w-[110px]" : "text-lg")}
                    style={{ fontFamily: "var(--shop-font-display)" }}
                  >
                    {item.name}
                  </p>
                </div>
                {!compact && item.description ? (
                  <p className="text-xs text-slate-500 mt-1">{item.description}</p>
                ) : null}
              </div>
              <span className={cn("font-semibold text-[#2f1b12]", compact ? "text-xs" : "text-sm")}>
                {formatPrice(item.price_cents)}
              </span>
            </div>
            <div className={cn("flex items-center gap-2 mt-3", showActions ? "" : "mt-2")}>
              {showActions ? (
                <>
                  <Button variant="outline" size="icon" onClick={() => updateCart(item, -1)}>
                    <Minus className="w-4 h-4" />
                  </Button>
                  <span className="text-sm font-semibold">{cartItem?.quantity || 0}</span>
                  <Button variant="outline" size="icon" onClick={() => updateCart(item, 1)}>
                    <Plus className="w-4 h-4" />
                  </Button>
                </>
              ) : cartItem ? (
                <span className="text-[11px] font-semibold rounded-full border border-[#e5d8c8] px-2 py-0.5 text-[#8c6b4f]">
                  {cartItem.quantity}x im Warenkorb
                </span>
              ) : null}
            </div>
            {!compact && cartItem ? (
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
  };

  useEffect(() => {
    if (!phone) return;
    if (/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(phone)) {
      if (!appointmentPhone) {
        setAppointmentPhone(phone);
      }
      return;
    }
    if (!/^\+?\d{6,}$/.test(phone)) {
      return;
    }
    const normalized = phone.startsWith("+") ? phone : `+${phone}`;
    const knownCodes = ["+49", "+43", "+41", "+90", "+31", "+33"];
    const matched = knownCodes.find((code) => normalized.startsWith(code)) || "+49";
    setCountryCode(matched);
    setCustomerPhone(normalized.replace(matched, "").replace(/\D/g, ""));
    if (!appointmentPhone) {
      setAppointmentPhone(normalized);
    }
  }, [phone]);

  useEffect(() => {
    const loadDraft = async () => {
      if (!draftToken || !shop) return;
      try {
        const response = await api.get(`/api/shop/draft/${draftToken}`);
        const payload = response.data?.payload;
        if (!payload) return;
        const items = (payload.items || []) as Array<any>;
        const nextCart: CartItem[] = [];
        items.forEach((it) => {
          const match = shop.menu.find((m) => m.id === it.id) || shop.menu.find((m) => m.name === it.name);
          if (!match) return;
          nextCart.push({
            id: match.id,
            name: match.name,
            price_cents: match.price_cents,
            quantity: it.quantity || 1,
            notes: it.customization || it.notes,
          });
        });
        if (nextCart.length) setCart(nextCart);
        if (payload.address) setAddress(payload.address);
        if (payload.address_location) {
          setAddressLocation(payload.address_location);
        }
        if (payload.note) setNotes(payload.note);
        if (payload.order_type) setOrderType(payload.order_type);
        if (payload.requested_time) {
          setRequestedTime(payload.requested_time);
          setCustomTime(payload.requested_time);
        }
        if (payload.customer_name) setCustomerName(payload.customer_name);
      } catch (err) {
        setError("Entwurf konnte nicht geladen werden.");
      }
    };
    loadDraft();
  }, [draftToken, shop]);

  const formattedPhone = `${countryCode}${customerPhone.replace(/\D/g, "")}`;

  const datetimeInputValue = (value: Date) => {
    const pad = (v: number) => v.toString().padStart(2, "0");
    return `${value.getFullYear()}-${pad(value.getMonth() + 1)}-${pad(value.getDate())}T${pad(value.getHours())}:${pad(
      value.getMinutes(),
    )}`;
  };

  const minCustomTime = useMemo(() => datetimeInputValue(new Date()), []);
  const maxCustomTime = useMemo(() => {
    const limit = new Date();
    limit.setDate(limit.getDate() + 2);
    return datetimeInputValue(limit);
  }, []);

  useEffect(() => {
    const fetchData = async () => {
      try {
        const response = await api.get<ShopResponse>(`/api/shop/${tenantId}`);
        setShop(response.data);
        setActiveCategory(response.data.categories[0] || null);
        setStopPolling(false);
      } catch (err: any) {
        setError("Speisekarte konnte nicht geladen werden.");
        if (err?.response?.status === 404) {
          setStopPolling(true);
        }
      } finally {
        setIsLoading(false);
      }
    };
    if (tenantId) fetchData();
  }, [tenantId]);

  useEffect(() => {
    if (!tenantId || stopPolling) return;
    const poll = async () => {
      try {
        const response = await api.get<ShopResponse>(`/api/shop/${tenantId}`);
        setShop((prev) => {
          if (!prev) return response.data;
          return {
            ...prev,
            best_sellers: response.data.best_sellers,
            recent_orders: response.data.recent_orders,
            reviews: response.data.reviews,
            reviews_avg: response.data.reviews_avg,
            reviews_count: response.data.reviews_count,
          };
        });
      } catch {
        // ignore background polling errors
      }
    };
    const interval = setInterval(poll, 15000);
    return () => clearInterval(interval);
  }, [tenantId, stopPolling]);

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
    if (!showAppointmentInstant || !isAppointmentOpen || !shop) return;
    fetchAppointmentSlots(appointmentDate, askPartySize ? appointmentParty : undefined);
  }, [showAppointmentInstant, isAppointmentOpen, appointmentDate, appointmentParty, shop]);

  useEffect(() => {
    if (!showAppointmentInstant || !shop || !bookAppointment) return;
    setIsAppointmentOpen(true);
  }, [showAppointmentInstant, shop, bookAppointment]);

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
  const onlineProvider = (shop?.payment_provider || "CASH").toUpperCase();
  const onlineEnabled = Boolean(shop?.payment_online_enabled) && onlineProvider !== "CASH";
  const cashEnabled = shop?.payment_cash_enabled ?? true;
  const onlineLabel = onlineProvider === "PAYPAL" ? "PayPal" : "Stripe";

  useEffect(() => {
    if (!onlineEnabled && paymentMethod === "ONLINE") {
      setPaymentMethod(cashEnabled ? "CASH" : "CASH");
    }
  }, [onlineEnabled, paymentMethod, cashEnabled]);

  useEffect(() => {
    if (!cashEnabled && onlineEnabled && paymentMethod === "CASH") {
      setPaymentMethod("ONLINE");
    }
  }, [cashEnabled, onlineEnabled, paymentMethod]);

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
    if (!cashEnabled) {
      setError("Barzahlung ist aktuell nicht verfügbar.");
      return;
    }
    try {
      setIsSubmitting(true);
      const response = await api.post("/api/shop/submit", {
        tenant_id: tenantId,
        phone,
        customer_phone: formattedPhone,
        customer_name: customerName,
        items: cart.map((item) => ({ id: item.id, quantity: item.quantity, notes: item.notes })),
        address,
        address_location: addressLocation,
        note: notes,
        order_type: orderType,
        requested_time: requestedTime,
        payment_method: "CASH",
      });
      let waLink = response.data?.wa_link;
      setIsCheckoutOpen(false);
      setCart([]);
      setSubmitResult({
        orderId: response.data?.order_id || "—",
        orderCode: response.data?.order_code || null,
        waLink,
      });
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
    if (!onlineEnabled) {
      setError("Online-Zahlung ist aktuell nicht verfügbar.");
      return;
    }
    try {
      setIsSubmitting(true);
      const response = await api.post("/api/shop/checkout", {
        tenant_id: tenantId,
        phone,
        customer_phone: formattedPhone,
        customer_name: customerName,
        items: cart.map((item) => ({ id: item.id, quantity: item.quantity, notes: item.notes })),
        address,
        address_location: addressLocation,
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
            <p
              className="text-2xl font-bold tracking-tight"
              style={{ fontFamily: "var(--shop-font-display)", color: themeAccent }}
            >
              {shop.name}
            </p>
            <span
              className={cn(
                "mt-1 inline-flex px-2 py-0.5 rounded-full text-[10px] font-semibold",
                shop.is_open ? "bg-emerald-100 text-emerald-700" : "bg-rose-100 text-rose-700",
              )}
            >
              {shop.is_open ? "Geöffnet" : "Geschlossen"}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <a
              href="#bewertungen"
              className="flex items-center gap-1 rounded-full border border-[#e5d8c8] bg-white px-2 py-0.5 text-xs text-[#8c6b4f] hover:text-[#2f1b12]"
            >
              <span className="text-amber-500">
                {"★".repeat(Math.max(0, Math.round(shop.reviews_avg || 0)))}
              </span>
              <span>{(shop.reviews_avg || 0).toFixed(1)}</span>
              <span>({shop.reviews_count || 0})</span>
            </a>
            {showAppointmentLink ? (
              <a
                href={shop.appointment_provider_url || "#"}
                className="rounded-full border border-[#e5d8c8] bg-white px-3 py-1 text-xs font-semibold text-[#2f1b12] hover:bg-[#f6f1ea]"
              >
                {shop.appointment_cta || "Termin buchen"}
              </a>
            ) : null}
            {showAppointmentInstant ? (
              <button
                type="button"
                className="rounded-full border border-[#e5d8c8] bg-white px-3 py-1 text-xs font-semibold text-[#2f1b12] hover:bg-[#f6f1ea]"
                onClick={() => {
                  setAppointmentResult(null);
                  setAppointmentError(null);
                  setIsAppointmentOpen(true);
                }}
              >
                {shop.appointment_cta || "Termin buchen"}
              </button>
            ) : null}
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
          </div>
        </div>
      </div>

      <main className="max-w-5xl mx-auto px-4 pb-28">
        {error ? <p className="text-sm text-rose-600 mt-4">{error}</p> : null}
        {shop.best_sellers?.length ? (
          <div className="mt-4 grid gap-4 rounded-3xl border border-[#f0e6dc] bg-[#fff8ef] p-4">
            {shop.best_sellers?.length ? (
              <Card className="border-[#e5d8c8] bg-white shadow-sm">
                <div className="p-4 space-y-3">
                  <div>
                    <p className="text-sm font-semibold text-[#2f1b12]">Bestseller</p>
                    <p className="text-xs text-[#8c6b4f]">Am meisten bestellt</p>
                  </div>
                  <div className="flex gap-3 overflow-x-auto pb-2 snap-x snap-mandatory">
                    {(shop.best_sellers || []).slice(0, 5).map((item, idx) => {
                      const match = shop.menu.find((m) => m.name === item.name);
                      if (!match) return null;
                      return (
                        <div key={`${item.name}-${idx}`} className="snap-start">
                          <ProductCard item={match} compact />
                        </div>
                      );
                    })}
                  </div>
                </div>
              </Card>
            ) : null}
          </div>
        ) : null}
        <div className="mt-6 flex gap-2 overflow-x-auto">
          {shop.categories.map((category) => (
            <button
              key={category}
              onClick={() => setActiveCategory(category)}
              className={cn(
                "px-4 py-2 rounded-full border text-sm whitespace-nowrap",
                activeCategory === category
                  ? "text-white"
                  : "bg-white border-[#e5d8c8] text-[#2f1b12]",
              )}
              style={activeCategory === category ? { backgroundColor: themeAccent, borderColor: themeAccent } : undefined}
            >
              {category}
            </button>
          ))}
        </div>
        <div className="grid gap-4 mt-6">
          {(activeCategory ? groupedMenu[activeCategory] : shop.menu || []).map((item) => (
            <ProductCard key={item.id} item={item} />
          ))}
        </div>
      </main>

      <div className="fixed bottom-4 left-0 right-0 px-4">
        <div className="max-w-5xl mx-auto">
          <div
            className="text-white rounded-2xl px-4 py-3 flex items-center justify-between shadow-lg"
            style={{ backgroundColor: themeAccent }}
          >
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
                <div className="space-y-2">
                  <label className="text-xs font-semibold text-slate-500 uppercase">Telefon</label>
                  <div className="grid grid-cols-[110px_1fr] gap-2">
                    <select
                      className="h-10 rounded-md border border-input bg-white px-2 text-sm"
                      value={countryCode}
                      onChange={(e) => setCountryCode(e.target.value)}
                    >
                      <option value="+49">🇩🇪 +49</option>
                      <option value="+43">🇦🇹 +43</option>
                      <option value="+41">🇨🇭 +41</option>
                      <option value="+90">🇹🇷 +90</option>
                      <option value="+31">🇳🇱 +31</option>
                      <option value="+33">🇫🇷 +33</option>
                    </select>
                    <Input
                      value={customerPhone}
                      onChange={(e) => setCustomerPhone(e.target.value)}
                      placeholder="z. B. 1571234567"
                    />
                  </div>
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
                      (orderType === "DELIVERY" && (!address || !deliveryCheck.ok)) ||
                      !customerName.trim() ||
                      !customerPhone.trim()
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
                        onClick={() => {
                          setRequestedTime(option);
                          setCustomTime("");
                        }}
                      >
                        {option}
                      </button>
                    ))}
                  </div>
                  <div className="space-y-2">
                    <label className="text-xs font-semibold text-slate-500 uppercase">Wunschzeit</label>
                    <Input
                      type="datetime-local"
                      value={customTime}
                      min={minCustomTime}
                      max={maxCustomTime}
                      onChange={(e) => {
                        setCustomTime(e.target.value);
                        setRequestedTime(e.target.value || "Sofort");
                      }}
                    />
                    <p className="text-[11px] text-slate-500">Bis max. 2 Tage im Voraus möglich.</p>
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
                    {cashEnabled ? (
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
                    ) : null}
                    <button
                      className={cn(
                        "px-4 py-3 rounded-xl border text-sm font-semibold",
                        paymentMethod === "ONLINE"
                          ? "border-emerald-400 bg-emerald-50 text-emerald-700"
                          : "border-[#e5d8c8] text-[#2f1b12]",
                        !onlineEnabled && "opacity-50 cursor-not-allowed",
                      )}
                      onClick={() => {
                        if (!onlineEnabled) return;
                        setPaymentMethod("ONLINE");
                      }}
                      disabled={!onlineEnabled}
                    >
                      💳 Online bezahlen ({onlineLabel})
                    </button>
                  </div>
                  {!onlineEnabled ? (
                    <p className="text-xs text-slate-500">Online-Zahlung ist aktuell nicht verfügbar.</p>
                  ) : null}
                  {!cashEnabled ? (
                    <p className="text-xs text-slate-500">Barzahlung ist aktuell nicht verfügbar.</p>
                  ) : null}
                  {!cashEnabled && !onlineEnabled ? (
                    <p className="text-xs text-rose-600">Aktuell ist keine Zahlungsart verfügbar.</p>
                  ) : null}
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
                      <span className="font-semibold text-slate-900">Telefon:</span>{" "}
                      {formattedPhone || "—"}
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
                      {paymentMethod === "CASH" ? "Barzahlung" : `Online (${onlineLabel})`}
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

      {isAppointmentOpen ? (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center px-4 z-30">
          <div className="w-full max-w-xl bg-white rounded-3xl p-6 shadow-xl">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm text-slate-500">Termin buchen</p>
                <p className="text-xl font-semibold">{shop.appointment_label || "Termin"}</p>
              </div>
              <button
                type="button"
                className="text-slate-400 hover:text-slate-600"
                onClick={() => setIsAppointmentOpen(false)}
              >
                ✕
              </button>
            </div>

            {appointmentResult ? (
              <div className="mt-6 text-center">
                <CheckCircle2 className="w-10 h-10 text-emerald-500 mx-auto" />
                <p className="mt-3 text-lg font-semibold">Bestätigung</p>
                <p className="text-sm text-slate-500">
                  Wir haben deinen Termin für {new Date(appointmentResult.start_time).toLocaleString("de-DE")} eingetragen.
                </p>
                <p className="mt-2 text-xs text-slate-400">Referenz: {appointmentResult.id}</p>
                <Button className="mt-4" onClick={() => setIsAppointmentOpen(false)}>
                  Schließen
                </Button>
              </div>
            ) : (
              <div className="mt-6 space-y-4">
                <div className="grid gap-4 md:grid-cols-2">
                  <div>
                    <label className="block text-xs font-semibold text-slate-500">Datum</label>
                    <Input
                      type="date"
                      value={appointmentDate}
                      onChange={(e) => setAppointmentDate(e.target.value)}
                    />
                  </div>
                  {askPartySize ? (
                    <div>
                      <label className="block text-xs font-semibold text-slate-500">Personen</label>
                      <Input
                        type="number"
                        min={1}
                        value={appointmentParty}
                        onChange={(e) => setAppointmentParty(Number(e.target.value || 1))}
                      />
                    </div>
                  ) : null}
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-500">Uhrzeit</label>
                  {appointmentLoading ? (
                    <p className="text-xs text-slate-400 mt-2">Slots werden geladen…</p>
                  ) : (
                    <div className="mt-2 space-y-4">
                      {Object.entries(slotGroups).map(([label, slots]) =>
                        slots.length ? (
                          <div key={label}>
                            <p className="text-[11px] font-semibold text-slate-400 uppercase tracking-wide">
                              {label}
                            </p>
                            <div className="mt-2 flex flex-wrap gap-2">
                              {slots.map((slot) => (
                                <button
                                  key={slot.time}
                                  type="button"
                                  disabled={!slot.available}
                                  onClick={() => setAppointmentTime(slot.time)}
                                  className={cn(
                                    "px-3 py-1 rounded-full border text-xs",
                                    slot.available
                                      ? "border-[#e5d8c8] text-[#2f1b12]"
                                      : "border-slate-200 text-slate-300",
                                    appointmentTime === slot.time ? "bg-[#2f1b12] text-white" : "bg-white",
                                  )}
                                >
                                  {slot.time}
                                </button>
                              ))}
                            </div>
                          </div>
                        ) : null,
                      )}
                      {!appointmentSlots.length && !appointmentLoading ? (
                        <p className="text-xs text-slate-400">Keine Slots verfügbar.</p>
                      ) : null}
                    </div>
                  )}
                </div>

                <div className="grid gap-4 md:grid-cols-2">
                  <div>
                    <label className="block text-xs font-semibold text-slate-500">Name</label>
                    <Input
                      value={appointmentName}
                      onChange={(e) => setAppointmentName(e.target.value)}
                      placeholder="Name"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-500">Telefon</label>
                    <Input
                      value={appointmentPhone}
                      onChange={(e) => setAppointmentPhone(e.target.value)}
                      placeholder="+49..."
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-500">Notiz</label>
                  <Textarea
                    value={appointmentNotes}
                    onChange={(e) => setAppointmentNotes(e.target.value)}
                    placeholder="Optional"
                  />
                </div>

                {appointmentError ? (
                  <p className="text-xs text-rose-600">{appointmentError}</p>
                ) : null}

                <div className="flex items-center justify-between">
                  <Button variant="outline" onClick={() => setIsAppointmentOpen(false)}>
                    Abbrechen
                  </Button>
                  <Button onClick={submitAppointment} disabled={appointmentLoading || !appointmentTime}>
                    Termin buchen
                  </Button>
                </div>
              </div>
            )}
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
              Deine Bestellnummer ist{" "}
              <span className="font-semibold">{submitResult.orderCode || submitResult.orderId}</span>.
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
        <div id="bewertungen" className="max-w-5xl mx-auto px-4 mt-6">
          <Card className="border-[#e5d8c8] bg-white shadow-sm">
            <div className="p-5 space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-semibold text-[#2f1b12]">Bewertungen</p>
                  <p className="text-xs text-[#8c6b4f]">
                    {shop.reviews_count || 0} Bewertungen · {(shop.reviews_avg || 0).toFixed(1)} Sterne
                  </p>
                </div>
              </div>
              <div className="space-y-3 text-sm">
                {(shop.reviews || []).length ? (
                  (shop.reviews || []).map((review, idx) => (
                    <div key={`review-${idx}`} className="rounded-xl border border-[#f0e6dc] bg-[#fdf9f4] p-3">
                      <div className="flex items-center gap-2">
                        <span className="text-amber-500">{"★".repeat(Math.max(0, review.rating || 0))}</span>
                        <span className="text-xs text-[#8c6b4f]">{formatRelativeTime(review.created_at)}</span>
                      </div>
                      {review.comment ? (
                        <p className="text-xs text-[#2f1b12] mt-2">“{review.comment}”</p>
                      ) : (
                        <p className="text-xs text-[#8c6b4f] mt-2">Danke für das Feedback!</p>
                      )}
                    </div>
                  ))
                ) : (
                  <p className="text-xs text-[#8c6b4f]">Noch keine Bewertungen vorhanden.</p>
                )}
              </div>
            </div>
          </Card>
        </div>
      </footer>
    </div>
  );
};
