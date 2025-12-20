import { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  FileText,
  LayoutDashboard,
  LogOut,
  Menu as MenuIcon,
  Settings,
  UtensilsCrossed,
  Bot,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTrigger } from "@/components/ui/sheet";
import { cn } from "@/lib/utils";
import { useAuth } from "@/hooks/use-auth";

const SIDEBAR_ITEMS = [
  { label: "Live Orders", href: "/dashboard/orders", icon: LayoutDashboard },
  { label: "Speisekarte", href: "/dashboard/menu", icon: UtensilsCrossed },
  { label: "Bot Simulator", href: "/dashboard/bot", icon: Bot },
  { label: "Berichte", href: "/dashboard/reports", icon: FileText },
  { label: "Broadcasts", href: "/dashboard/broadcasts", icon: FileText },
  { label: "Feedback", href: "/dashboard/reviews", icon: FileText },
  { label: "Einstellungen", href: "/dashboard/settings", icon: Settings },
];

export const DashboardLayout = () => {
  const { logout, user } = useAuth();
  const navigate = useNavigate();
  const [isMobileOpen, setIsMobileOpen] = useState(false);

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  const SidebarContent = () => (
    <div className="flex flex-col h-full bg-slate-900 text-slate-100">
      <div className="p-6 border-b border-slate-800">
        <h1 className="text-xl font-black tracking-tighter text-white">
          GASTRO<span className="text-blue-500">DIRECT</span>
        </h1>
        <p className="text-xs text-slate-500 mt-1 uppercase tracking-widest">Admin Konsole</p>
      </div>

      <nav className="flex-1 p-4 space-y-1">
        {SIDEBAR_ITEMS.map((item) => (
          <NavLink
            key={item.href}
            to={item.href}
            onClick={() => setIsMobileOpen(false)}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-3 px-3 py-2.5 rounded-md text-sm font-medium transition-colors",
                isActive ? "bg-blue-600 text-white shadow-md" : "text-slate-400 hover:text-white hover:bg-slate-800",
              )
            }
          >
            <item.icon className="w-5 h-5" />
            {item.label}
          </NavLink>
        ))}

      </nav>

      <div className="p-4 border-t border-slate-800 bg-slate-950">
        <div className="flex items-center gap-3 mb-4 px-2">
          <div className="w-8 h-8 rounded-full bg-blue-500 flex items-center justify-center text-xs font-bold">
            {user?.email?.[0]?.toUpperCase() || "U"}
          </div>
          <div className="overflow-hidden">
            <p className="text-sm font-medium truncate">{user?.email}</p>
            <p className="text-xs text-slate-500 truncate">Owner</p>
          </div>
        </div>
        <Button variant="destructive" className="w-full justify-start gap-2" onClick={handleLogout}>
          <LogOut className="w-4 h-4" />
          Abmelden
        </Button>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-slate-50">
      <aside className="hidden md:flex w-64 flex-col fixed inset-y-0 z-50">
        <SidebarContent />
      </aside>

      <div className="md:hidden fixed top-0 left-0 right-0 z-40 bg-slate-900 p-4 flex justify-between items-center shadow-md">
        <span className="font-bold text-white">GastroDirect</span>
        <Sheet open={isMobileOpen} onOpenChange={setIsMobileOpen}>
          <SheetTrigger asChild>
            <Button variant="ghost" size="icon" className="text-white">
              <MenuIcon />
            </Button>
          </SheetTrigger>
          <SheetContent side="left" className="p-0 w-72 border-r-slate-800">
            <SidebarContent />
          </SheetContent>
        </Sheet>
      </div>

      <main className="flex-1 md:pl-64 pt-16 md:pt-0 min-h-screen transition-all">
        <div className="max-w-7xl mx-auto p-4 md:p-8 animate-in fade-in duration-500">
          <Outlet />
        </div>
      </main>
    </div>
  );
};
