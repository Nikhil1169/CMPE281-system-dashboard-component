// Same layout everywhere (paper 5.1): top bar with logo, search, alert bell and user menu; a left menu
// that depends on the role; the content area. Staff pages add a status strip. Below 768 px the left menu
// becomes a bottom bar.
import * as React from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import * as DM from "@radix-ui/react-dropdown-menu";
import { AnimatePresence, motion } from "motion/react";
import { Activity, Bell, BrainCircuit, Ellipsis, Building2, CalendarClock, ChartPie, Cpu, DatabaseBackup, FileText, FlaskConical, HeartPulse, House, LayoutGrid, LogOut, Map, Moon, Search, Settings, Sun, WifiOff } from "lucide-react";
import { useQueryClient, useQuery } from "@tanstack/react-query";
import { ApiClient } from "@/api/ApiClient";
import { LiveClient } from "@/api/LiveClient";
import { useAuthStore } from "@/store/AuthStore";
import { useHouseStore } from "@/store/HouseStore";
import { useMe } from "@/hooks/api";
import { STATUS, STATUS_ORDER, cn, labelOf, timeAgo } from "@/lib/status";
import { Shape } from "@/components/status/StatusShape";
import { NumberTicker } from "@/components/motion";
import { applyTheme } from "@/lib/theme";

const ICONS: Record<string, React.ElementType> = {
  home: House, ops: Activity, map: Map, floor: LayoutGrid, devices: Cpu, alerts: ChartPie, reports: FileText, settings: Settings, health: HeartPulse,
  routine: CalendarClock, ai: BrainCircuit, simulator: FlaskConical, backups: DatabaseBackup,
};

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2 font-semibold tracking-tight text-ink", className)}>
      <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden><path d="M12 2.5 3 9v12.5h6.5v-7h5v7H21V9z" fill="currentColor" /><circle cx="12" cy="10.5" r="2" fill="var(--bg)" /></svg>
      SafeNest
    </span>
  );
}

function menuPath(key: string, path: string, houseIds: string[]) {
  if (key === "home") return houseIds.length ? `/home/${houseIds[0]}` : "/houses/new";
  if (key === "floor") return houseIds.length ? `/houses/${houseIds[0]}/floor` : "/map";
  return path;
}

export function AppShell() {
  const { data: me } = useMe();
  const user = useAuthStore((s) => s.user);
  const live = useHouseStore((s) => s.liveStatus);
  const loc = useLocation();
  const menu = me?.menu ?? [];
  const houseIds = me?.houseIds ?? user?.houseIds ?? [];
  return (
    <div className="min-h-full">
      <TopBar />
      {user?.role === "staff" && <StatusStrip />}
      <AnimatePresence>
        {live === "paused" && (
          <motion.div initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} role="status"
            className="sticky top-14 z-30 flex items-center justify-center gap-2 bg-st-yellow-soft px-4 py-2 text-sm text-st-yellow-ink">
            <WifiOff size={16} /> Live updates paused. Reconnecting…
          </motion.div>
        )}
      </AnimatePresence>
      <div className="mx-auto flex max-w-[1440px]">
        <nav aria-label="Main" className="sticky top-14 hidden h-[calc(100vh-56px)] w-60 shrink-0 flex-col gap-1 border-r border-hairline px-3 py-5 md:flex">
          {menu.map((m) => {
            const Icon = ICONS[m.key] ?? Building2;
            const to = menuPath(m.key, m.path, houseIds);
            const active = loc.pathname.startsWith(m.path) || (m.key === "home" && loc.pathname.startsWith("/home")) || (m.key === "floor" && loc.pathname.includes("/floor"));
            return (
              <NavLink key={m.key} to={to} className={cn("group relative flex h-11 items-center gap-3 rounded-lg px-3 text-[15px] transition-colors", active ? "text-ink font-medium" : "text-muted hover:text-ink hover:bg-surface-2")}>
                {active && <motion.span layoutId="nav-active" className="absolute inset-0 rounded-lg bg-surface shadow-card" transition={{ type: "spring", stiffness: 500, damping: 40 }} />}
                <Icon size={18} className="relative" />
                <span className="relative">{m.label}</span>
              </NavLink>
            );
          })}
          <div className="mt-auto px-3 text-xs text-muted">
            <span className="inline-flex items-center gap-1.5">
              <span className={cn("h-2 w-2 rounded-full", live === "live" ? "bg-st-green" : live === "paused" ? "bg-st-yellow" : "bg-st-gray")} />
              {live === "live" ? "Live" : live === "paused" ? "Paused" : "Connecting"}
            </span>
            <span className="ml-2">Group I · CMPE 281</span>
          </div>
        </nav>
        <main id="main" className="min-w-0 flex-1 px-4 pb-24 pt-6 md:px-8 md:pb-10">
          <Outlet />
        </main>
      </div>
      {/* phone: bottom bar */}
      <nav aria-label="Main" className="fixed inset-x-0 bottom-0 z-40 flex justify-around border-t border-hairline bg-surface/95 backdrop-blur md:hidden">
        {(menu.length > 5 ? menu.slice(0, 4) : menu).map((m) => {
          const Icon = ICONS[m.key] ?? Building2;
          return (
            <NavLink key={m.key} to={menuPath(m.key, m.path, houseIds)} className={({ isActive }) => cn("flex h-16 flex-1 flex-col items-center justify-center gap-0.5 text-[12px]", isActive ? "text-accent" : "text-muted")}>
              <Icon size={20} />{m.label.split(" ")[0]}
            </NavLink>
          );
        })}
        {menu.length > 5 && <MoreMenu items={menu.slice(4)} houseIds={houseIds} />}
      </nav>
    </div>
  );
}

/** Phone bottom bar: the entries that do not fit (a role has more than five). */
function MoreMenu({ items, houseIds }: { items: { key: string; label: string; path: string }[]; houseIds: string[] }) {
  const nav = useNavigate();
  const { pathname } = useLocation();
  const active = items.some((m) => pathname.startsWith(menuPath(m.key, m.path, houseIds)));
  return (
    <DM.Root>
      <DM.Trigger asChild>
        <button className={cn("flex h-16 flex-1 flex-col items-center justify-center gap-0.5 text-[12px] cursor-pointer", active ? "text-accent" : "text-muted")} aria-label="More pages">
          <Ellipsis size={20} />More
        </button>
      </DM.Trigger>
      <DM.Portal>
        <DM.Content side="top" align="end" sideOffset={8} className="z-50 min-w-56 rounded-xl border border-hairline bg-surface p-1.5 shadow-pop">
          {items.map((m) => {
            const Icon = ICONS[m.key] ?? Building2;
            return (
              <DM.Item key={m.key} onSelect={() => nav(menuPath(m.key, m.path, houseIds))}
                className="flex h-11 cursor-pointer items-center gap-3 rounded-lg px-3 text-[15px] text-ink outline-none data-[highlighted]:bg-surface-2">
                <Icon size={18} className="text-muted" />{m.label}
              </DM.Item>
            );
          })}
        </DM.Content>
      </DM.Portal>
    </DM.Root>
  );
}

function TopBar() {
  const user = useAuthStore((s) => s.user);
  const nav = useNavigate();
  const qc = useQueryClient();
  const [q, setQ] = React.useState("");
  const [theme, setTheme] = React.useState<"light" | "dark">(() => (document.documentElement.dataset.theme as "light" | "dark") ?? "light");
  const logout = async () => {
    try { await ApiClient.post("/auth/logout", { refreshToken: useAuthStore.getState().refreshToken }); } catch { /* ignore */ }
    LiveClient.disconnect();
    useAuthStore.getState().clear();
    qc.clear();
    nav("/login");
  };
  const toggleTheme = async () => {
    const t = theme === "light" ? "dark" : "light";
    setTheme(t);
    applyTheme(t);
    try {
      const p = await ApiClient.get<any>("/users/me/preferences");
      await ApiClient.put("/users/me/preferences", { ...p, theme: t });
    } catch { /* saved locally only */ }
  };
  return (
    <header className="sticky top-0 z-40 h-14 border-b border-hairline bg-bg/85 backdrop-blur">
      <div className="mx-auto flex h-full max-w-[1440px] items-center gap-3 px-4 md:px-6">
        <a href="#main" className="sr-only focus:not-sr-only">Skip to content</a>
        <Link to="/" className="rounded-md"><Logo /></Link>
        <form className="relative ml-2 hidden max-w-sm flex-1 sm:block" role="search" onSubmit={(e) => { e.preventDefault(); nav(`/map?q=${encodeURIComponent(q)}`); }}>
          <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search homes by name or address" aria-label="Search homes"
            className="h-10 w-full rounded-lg border border-hairline bg-surface pl-9 pr-3 text-[15px] outline-none focus:border-accent focus:ring-3 focus:ring-accent/15" />
        </form>
        <div className="ml-auto flex items-center gap-1">
          <button onClick={toggleTheme} aria-label={theme === "light" ? "Switch to dark theme" : "Switch to light theme"} className="grid h-10 w-10 place-items-center rounded-lg text-muted hover:bg-surface-2 hover:text-ink active:scale-95 transition cursor-pointer">
            {theme === "light" ? <Moon size={18} /> : <Sun size={18} />}
          </button>
          <AlertBell />
          <DM.Root>
            <DM.Trigger asChild>
              <button className="ml-1 flex h-10 items-center gap-2 rounded-lg px-2 hover:bg-surface-2 active:scale-[0.98] transition cursor-pointer" aria-label="User menu">
                <span className="grid h-8 w-8 place-items-center rounded-full bg-ink text-[13px] font-semibold text-bg">{user?.name?.split(" ").map((p) => p[0]).join("").slice(0, 2)}</span>
                <span className="hidden text-left leading-tight lg:block">
                  <span className="block text-sm font-medium text-ink">{user?.name}</span>
                  <span className="block text-xs text-muted">{user?.role === "device_team" ? "Device team" : user?.role === "staff" ? "Service staff" : "Home owner"}</span>
                </span>
              </button>
            </DM.Trigger>
            <DM.Portal>
              <DM.Content align="end" sideOffset={6} className="z-50 min-w-48 rounded-xl bg-surface p-1.5 shadow-pop">
                <DM.Item onSelect={() => nav("/settings")} className="flex h-10 cursor-pointer items-center gap-2 rounded-lg px-3 text-[15px] outline-none data-[highlighted]:bg-surface-2"><Settings size={16} />Settings</DM.Item>
                <DM.Item onSelect={logout} className="flex h-10 cursor-pointer items-center gap-2 rounded-lg px-3 text-[15px] outline-none data-[highlighted]:bg-surface-2"><LogOut size={16} />Log out</DM.Item>
              </DM.Content>
            </DM.Portal>
          </DM.Root>
        </div>
      </div>
    </header>
  );
}

function AlertBell() {
  const unread = useHouseStore((s) => s.unread);
  const all = useHouseStore((s) => s.events);
  const events = React.useMemo(() => all.filter((e) => e.type === "alert.created").slice(0, 8), [all]);
  const markRead = useHouseStore((s) => s.markRead);
  const nav = useNavigate();
  return (
    <DM.Root onOpenChange={(o) => o && markRead()}>
      <DM.Trigger asChild>
        <button aria-label={`Alerts, ${unread} new`} className="relative grid h-10 w-10 place-items-center rounded-lg text-muted hover:bg-surface-2 hover:text-ink active:scale-95 transition cursor-pointer">
          <Bell size={18} />
          <AnimatePresence>
            {unread > 0 && (
              <motion.span key={unread} initial={{ scale: 0.4, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} exit={{ scale: 0.4, opacity: 0 }}
                className="absolute -right-0.5 -top-0.5 grid h-5 min-w-5 place-items-center rounded-full bg-st-red px-1 text-[11px] font-semibold text-white">{unread}</motion.span>
            )}
          </AnimatePresence>
        </button>
      </DM.Trigger>
      <DM.Portal>
        <DM.Content align="end" sideOffset={6} className="z-50 w-80 rounded-xl bg-surface p-2 shadow-pop">
          <p className="px-2 py-1.5 text-sm font-semibold text-ink">Live alerts</p>
          {events.length === 0 && <p className="px-2 py-4 text-sm text-muted">No new alerts since you opened the page.</p>}
          {events.map((e) => {
            const d = e.data as any;
            return (
              <DM.Item key={d.alertId} onSelect={() => nav(`/alerts/${d.alertId}`)} className="flex cursor-pointer items-start gap-2 rounded-lg px-2 py-2 outline-none data-[highlighted]:bg-surface-2">
                <Shape shape={d.severity === "emergency" ? "octagon" : d.severity === "info" ? "circle" : "triangle"} color={d.severity === "emergency" ? "var(--red)" : d.severity === "info" ? "var(--gray)" : "var(--yellow)"} size={12} className="mt-1" />
                <span className="text-sm"><span className="font-medium text-ink">{labelOf(d.type)}</span> <span className="text-muted">· {d.houseId} · {timeAgo(e.ts)}</span></span>
              </DM.Item>
            );
          })}
        </DM.Content>
      </DM.Portal>
    </DM.Root>
  );
}

/** Staff status strip: counts of houses by color, updated by stats.tick every 10 s. */
function StatusStrip() {
  const { data: tick } = useQuery<any>({ queryKey: ["tick"], queryFn: async () => (await ApiClient.get<any>("/dashboard/admin/stats", { range: "24h" })), staleTime: Infinity });
  const by = tick?.houses?.byStatus;
  return (
    <div className="border-b border-hairline bg-surface">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center gap-x-6 gap-y-1 px-4 py-2 text-sm md:px-6">
        <span className="font-medium text-ink">All homes</span>
        {STATUS_ORDER.map((s) => (
          <Link key={s} to={`/map?status=${s}`} className="inline-flex items-center gap-1.5 rounded px-1 text-body hover:text-ink">
            <Shape shape={STATUS[s].shape} color={STATUS[s].color} size={11} />
            {STATUS[s].word} <NumberTicker value={by?.[s] ?? 0} className="font-semibold text-ink tabular-nums" />
          </Link>
        ))}
        <span className="ml-auto text-muted">Devices online <NumberTicker value={tick?.devices?.online ?? 0} className="font-semibold text-ink" /> · AI latency {tick?.ai?.latencyMs ?? "—"} ms</span>
      </div>
    </div>
  );
}
