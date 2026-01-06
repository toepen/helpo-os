import { useEffect, useMemo, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { ChevronDown, HelpCircle, LogOut, Menu as MenuIcon, Search } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Sheet, SheetContent, SheetTrigger } from "@/components/ui/sheet";
import { cn } from "@/lib/utils";
import { useAuth } from "@/hooks/use-auth";
import { useVertical } from "@/hooks/use-vertical";
import { useTenantSettings } from "@/hooks/use-tenant-settings";
import { api } from "@/lib/api";
import { NotificationProvider } from "@/components/notifications/notification-provider";

export const DashboardLayout = () => {
  const { logout, user, switchTenant, isSwitchingTenant, switchingTenantName } = useAuth();
  const { vertical } = useVertical();
  const { data: settings } = useTenantSettings();
  const navigate = useNavigate();
  const location = useLocation();
  const [isMobileOpen, setIsMobileOpen] = useState(false);
  const [ordersCount, setOrdersCount] = useState({ total: 0, newCount: 0, unassignedReady: 0 });
  const [pendingAppointments, setPendingAppointments] = useState(0);
  const [inboxAttention, setInboxAttention] = useState(0);
  const featureFlags = settings?.feature_flags || {};
  const ordersEnabled = featureFlags.orders !== false;
  const appointmentsEnabled = featureFlags.appointments !== false;
  const driversEnabled = featureFlags.drivers !== false;
  const inboxEnabled = featureFlags.inbox !== false;

  useEffect(() => {
    if (!ordersEnabled) return;
    const loadCounts = async () => {
      try {
        const res = await api.get("/api/orders");
        const data = (res.data as any[]) || [];
        const total = data.length;
        const newCount = data.filter((o) => o.status === "NEW").length;
        const unassignedReady = data.filter(
          (o) => o.status === "READY" && o.order_type === "DELIVERY" && !o.driver_id,
        ).length;
        setOrdersCount({ total, newCount, unassignedReady });
      } catch (err) {
        setOrdersCount({ total: 0, newCount: 0, unassignedReady: 0 });
      }
    };
    loadCounts();
    const interval = window.setInterval(loadCounts, 30000);
    return () => window.clearInterval(interval);
  }, [ordersEnabled]);

  useEffect(() => {
    if (!appointmentsEnabled) return;
    const loadAppointments = async () => {
      try {
        const res = await api.get("/api/appointments?status=PENDING");
        const rows = (res.data as any[]) || [];
        setPendingAppointments(rows.length);
      } catch (err) {
        setPendingAppointments(0);
      }
    };
    loadAppointments();
    const interval = window.setInterval(loadAppointments, 30000);
    return () => window.clearInterval(interval);
  }, [appointmentsEnabled]);

  useEffect(() => {
    if (!inboxEnabled) return;
    const loadInbox = async () => {
      try {
        const res = await api.get("/api/inbox/conversations");
        const rows = res.data.conversations || [];
        const count = rows.filter(
          (c: any) => c.mode === "HUMAN" || c.last_message?.sender_type === "USER",
        ).length;
        setInboxAttention(count);
      } catch (err) {
        setInboxAttention(0);
      }
    };
    loadInbox();
    const interval = window.setInterval(loadInbox, 30000);
    return () => window.clearInterval(interval);
  }, [inboxEnabled]);

  const canAccess = (featureFlag?: string, roles?: string[]) => {
    if (featureFlag && featureFlags[featureFlag] === false) return false;
    if (roles && roles.length > 0 && user?.role && !roles.includes(user.role)) return false;
    return true;
  };

  const navItems = useMemo(
    () => vertical.nav.filter((item) => canAccess(item.featureFlag, item.roles)),
    [vertical, settings],
  );

  const activeItem = useMemo(() => {
    const current = navItems.find((item) => location.pathname.startsWith(item.href));
    if (current) return current;
    return navItems.find((item) => item.href === "/dashboard/orders") || navItems[0];
  }, [location.pathname, navItems]);

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  const groupLabelForItem = (label: string) => {
    const lower = label.toLowerCase();
    if (lower.includes("orders") || lower.includes("aufträge") || lower.includes("live")) return "Build";
    if (lower.includes("speisekarte") || lower.includes("anfragen") || lower.includes("fahrstunden")) return "Build";
    if (lower.includes("termine") || lower.includes("reservierungen")) return "Operations";
    if (lower.includes("broadcast") || lower.includes("feedback") || lower.includes("templates")) return "Engage";
    if (lower.includes("berichte") || lower.includes("reports")) return "Monitor";
    if (lower.includes("bot") || lower.includes("preview")) return "Tools";
    if (lower.includes("fahrer") || lower.includes("drivers")) return "Operations";
    if (lower.includes("einstellungen") || lower.includes("settings")) return "System";
    return "General";
  };

  const groupedNavItems = useMemo(() => {
    const grouped = new Map<string, typeof navItems>();
    navItems.forEach((item) => {
      const group = groupLabelForItem(item.label);
      const list = grouped.get(group) || [];
      list.push(item);
      grouped.set(group, list);
    });
    return Array.from(grouped.entries());
  }, [navItems]);

  const supportEmail = import.meta.env.VITE_SUPPORT_EMAIL as string | undefined;
  const supportWhatsapp = import.meta.env.VITE_SUPPORT_WHATSAPP as string | undefined;
  const supportStatusUrl = import.meta.env.VITE_SUPPORT_STATUS_URL as string | undefined;
  const whatsappLink = supportWhatsapp
    ? `https://wa.me/${supportWhatsapp.replace(/[^0-9]+/g, "")}`
    : undefined;

  const SidebarContent = () => (
    <div className="flex flex-col h-full min-h-0 bg-slate-50 text-slate-800">
      <div className="p-4">
        <div className="flex items-center gap-2">
          <span className="inline-flex h-8 w-8 items-center justify-center rounded-xl bg-[color:var(--accent-50)] shadow-sm ring-1 ring-[color:var(--accent-100)]">
            <svg viewBox="0 0 24 24" className="h-4 w-4 text-[color:var(--accent-500)]" fill="currentColor" aria-hidden="true">
              <circle cx="6" cy="6" r="2" />
              <circle cx="12" cy="6" r="2" />
              <circle cx="18" cy="6" r="2" />
              <circle cx="6" cy="12" r="2" />
              <circle cx="12" cy="12" r="2" />
              <circle cx="18" cy="12" r="2" />
              <circle cx="6" cy="18" r="2" />
              <circle cx="12" cy="18" r="2" />
            </svg>
          </span>
          <div>
            <h1 className="text-lg font-semibold tracking-tight text-slate-900">Helpo</h1>
            <p className="text-[11px] uppercase tracking-[0.2em] text-slate-400">
              {vertical.label} OS
            </p>
          </div>
        </div>
        <details className="mt-5 group rounded-xl bg-white px-3 py-2.5 text-sm shadow-sm ring-1 ring-slate-200">
          <summary className="flex cursor-pointer items-center justify-between list-none">
            <div className="flex items-center gap-2">
              <span className="inline-flex h-6 w-6 items-center justify-center rounded-lg bg-slate-100 text-[11px] font-semibold text-slate-600">
                {(user?.tenantName || vertical.label || "Workspace").slice(0, 1).toUpperCase()}
              </span>
              <div>
                <p className="font-medium text-slate-800 leading-tight">
                  {user?.tenantName || `${vertical.label} Workspace`}
                </p>
                <p className="text-[11px] text-slate-400">Standort</p>
              </div>
            </div>
            <ChevronDown className="h-4 w-4 text-slate-400 transition-transform group-open:rotate-180" />
          </summary>
          {user?.tenants?.length ? (
            <div className="mt-3 border-t border-slate-100 pt-2">
              {user.tenants.map((tenant) => (
                <button
                  key={tenant.tenantId}
                  type="button"
                  onClick={() => switchTenant(tenant.tenantId)}
                  className={`flex w-full items-center justify-between rounded-lg px-2 py-2 text-left text-sm transition-colors ${
                    tenant.tenantId === user.tenantId
                      ? "bg-[color:var(--accent-50)] text-[color:var(--accent-700)]"
                      : "text-slate-600 hover:bg-slate-50"
                  }`}
                >
                  <span className="font-medium">{tenant.tenantName}</span>
                  <span className="text-[10px] uppercase tracking-[0.2em] text-slate-400">
                    {tenant.role}
                  </span>
                </button>
              ))}
            </div>
          ) : null}
        </details>
      </div>

      <nav className="flex-1 min-h-0 px-3 pb-3 space-y-3 overflow-y-auto">
        {groupedNavItems.map(([group, items]) => (
          <div key={group} className="space-y-1.5">
            <p className="px-2 text-[11px] font-semibold uppercase tracking-[0.2em] text-slate-400">
              {group}
            </p>
            {items.map((item) => (
              <NavLink
                key={item.href}
                to={item.href}
                onClick={() => setIsMobileOpen(false)}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-3 px-2.5 py-2 rounded-lg text-[14px] font-medium transition-colors",
                    isActive
                      ? "bg-[color:var(--accent-50)] text-[color:var(--accent-700)]"
                      : "text-slate-500 hover:text-slate-900 hover:bg-white",
                  )
                }
              >
                <item.icon className="w-5 h-5" />
                <span className="flex-1">{item.label}</span>
                {item.href === "/dashboard/orders" && ordersEnabled && ordersCount.newCount > 0 ? (
                  <span className="ml-auto inline-flex min-w-[22px] items-center justify-center rounded-full bg-[color:var(--accent-600)] px-2 py-0.5 text-[10px] font-semibold text-white">
                    {ordersCount.newCount}
                  </span>
                ) : null}
                {item.href === "/dashboard/appointments" && appointmentsEnabled && pendingAppointments > 0 ? (
                  <span className="ml-auto inline-flex min-w-[22px] items-center justify-center rounded-full bg-[color:var(--accent-600)] px-2 py-0.5 text-[10px] font-semibold text-white">
                    {pendingAppointments}
                  </span>
                ) : null}
                {item.href === "/dashboard/inbox" && inboxEnabled && inboxAttention > 0 ? (
                  <span className="ml-auto inline-flex min-w-[22px] items-center justify-center rounded-full bg-[color:var(--accent-600)] px-2 py-0.5 text-[10px] font-semibold text-white">
                    {inboxAttention}
                  </span>
                ) : null}
                {item.href === "/dashboard/drivers" && driversEnabled && ordersCount.unassignedReady > 0 ? (
                  <span className="ml-auto inline-flex min-w-[22px] items-center justify-center rounded-full bg-[color:var(--accent-600)] px-2 py-0.5 text-[10px] font-semibold text-white">
                    {ordersCount.unassignedReady}
                  </span>
                ) : null}
              </NavLink>
            ))}
          </div>
        ))}
      </nav>

      <div className="p-3 bg-slate-50">
        <div className="mb-3 rounded-xl border border-slate-200 bg-white px-3 py-2.5 shadow-sm">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-800">
            <HelpCircle className="h-4 w-4 text-[color:var(--accent-500)]" />
            Support
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Sofort Hilfe bei Ausfällen oder Fragen. Wir antworten schnell.
          </p>
          <div className="mt-2 flex flex-wrap gap-2">
            {whatsappLink ? (
              <a
                className="inline-flex items-center rounded-lg bg-[color:var(--accent-600)] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[color:var(--accent-700)]"
                href={whatsappLink}
                target="_blank"
                rel="noreferrer"
              >
                WhatsApp
              </a>
            ) : null}
            {supportEmail ? (
              <a
                className="inline-flex items-center rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-600 hover:border-slate-300 hover:text-slate-900"
                href={`mailto:${supportEmail}`}
              >
                E‑Mail
              </a>
            ) : null}
            {supportStatusUrl ? (
              <a
                className="inline-flex items-center rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-600 hover:border-slate-300 hover:text-slate-900"
                href={supportStatusUrl}
                target="_blank"
                rel="noreferrer"
              >
                Status
              </a>
            ) : null}
          </div>
          {!whatsappLink && !supportEmail && !supportStatusUrl ? (
            <p className="mt-2 text-[11px] text-slate-400">
              Support-Kontakt in `VITE_SUPPORT_EMAIL` oder `VITE_SUPPORT_WHATSAPP` setzen.
            </p>
          ) : null}
        </div>
        <div className="flex items-center gap-3 mb-2 px-2">
          <div className="w-8 h-8 rounded-full bg-white shadow-sm flex items-center justify-center text-xs font-bold text-slate-700">
            {user?.email?.[0]?.toUpperCase() || "U"}
          </div>
          <div className="overflow-hidden">
            <p className="text-sm font-medium truncate text-slate-800">{user?.email}</p>
            <p className="text-xs text-slate-500 truncate">{user?.role || "Owner"}</p>
          </div>
        </div>
        <Button
          variant="ghost"
          className="w-full justify-start gap-2 text-slate-600 hover:text-rose-600 hover:bg-rose-50"
          onClick={handleLogout}
        >
          <LogOut className="w-4 h-4" />
          Abmelden
        </Button>
      </div>
    </div>
  );

  return (
    <div
      className="flex min-h-screen bg-slate-100"
      style={settings?.ui_theme?.font_family ? { fontFamily: settings.ui_theme.font_family } : undefined}
    >
      {isSwitchingTenant ? (
        <div className="fixed right-6 top-20 z-50 rounded-full bg-slate-900 px-4 py-2 text-xs font-semibold text-white shadow-lg">
          Wechsel zu {switchingTenantName || "Standort"}...
        </div>
      ) : null}
      <NotificationProvider />
      <aside className="hidden md:flex w-72 flex-col fixed inset-y-0 z-50">
        <SidebarContent />
      </aside>

      <div className="md:hidden fixed top-0 left-0 right-0 z-40 bg-white p-3 flex justify-between items-center shadow-sm">
        <div className="flex items-center gap-2">
          <span className="inline-flex h-7 w-7 items-center justify-center rounded-lg bg-[color:var(--accent-50)] shadow-sm ring-1 ring-[color:var(--accent-100)]">
            <svg viewBox="0 0 24 24" className="h-3.5 w-3.5 text-[color:var(--accent-500)]" fill="currentColor" aria-hidden="true">
              <circle cx="6" cy="6" r="2" />
              <circle cx="12" cy="6" r="2" />
              <circle cx="18" cy="6" r="2" />
              <circle cx="6" cy="12" r="2" />
              <circle cx="12" cy="12" r="2" />
              <circle cx="18" cy="12" r="2" />
              <circle cx="6" cy="18" r="2" />
              <circle cx="12" cy="18" r="2" />
            </svg>
          </span>
          <div>
            <span className="font-semibold text-slate-900 leading-tight">Helpo</span>
            <span className="ml-2 text-[10px] uppercase tracking-[0.2em] text-slate-400">
              {vertical.label} OS
            </span>
          </div>
        </div>
        <Sheet open={isMobileOpen} onOpenChange={setIsMobileOpen}>
          <SheetTrigger asChild>
            <Button variant="ghost" size="icon" className="text-slate-700">
              <MenuIcon />
            </Button>
          </SheetTrigger>
          <SheetContent side="left" className="p-0 w-80 border-r-slate-800">
            <SidebarContent />
          </SheetContent>
        </Sheet>
      </div>

      <main className="flex-1 md:pl-72 pt-16 md:pt-0 min-h-screen transition-all">
        <div className="w-full p-4 md:p-5">
          {vertical.widgets?.dashboardTop ? (
            <div className="mb-4">{vertical.widgets.dashboardTop}</div>
          ) : null}
          <Outlet />
        </div>
      </main>
    </div>
  );
};
