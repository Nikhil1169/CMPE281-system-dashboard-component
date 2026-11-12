// Login (F1.1, Template 1): e-mail + password, forgot password, role-based landing (Decision Table 4).
import * as React from "react";
import { useNavigate } from "react-router-dom";
import { motion, useReducedMotion } from "motion/react";
import { ApiClient, ApiError } from "@/api/ApiClient";
import { useAuthStore } from "@/store/AuthStore";
import type { Me, User } from "@/api/types";
import { Button, Dialog, Field, Input, Notice } from "@/components/ui";
import { Logo } from "@/components/layout/AppShell";
import { applyTheme } from "@/lib/theme";

const DEMO = [
  { label: "Owner, 1 home", email: "maria@example.com" },
  { label: "Owner, 2 homes", email: "james@example.com" },
  { label: "Device team", email: "dev@safenest.io" },
  { label: "Service staff", email: "staff@safenest.io" },
];

export default function LoginPage() {
  const nav = useNavigate();
  const setTokens = useAuthStore((s) => s.setTokens);
  const [email, setEmail] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [err, setErr] = React.useState<string | null>(null);
  const [fieldErr, setFieldErr] = React.useState<Record<string, string>>({});
  const [busy, setBusy] = React.useState(false);
  const [forgot, setForgot] = React.useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null); setFieldErr({});
    if (!email.includes("@")) { setFieldErr({ email: "Enter your e-mail address" }); return; }
    if (!password) { setFieldErr({ password: "Enter your password" }); return; }
    setBusy(true);
    try {
      const r = await ApiClient.post<{ accessToken: string; refreshToken: string; user: User }>("/auth/login", { email, password });
      setTokens(r.accessToken, r.refreshToken, r.user);
      const me = await ApiClient.get<Me>("/auth/me");
      if (me.preferences?.theme) applyTheme(me.preferences.theme);
      try { sessionStorage.setItem("safenest.sound", JSON.stringify(!!me.preferences?.notify?.sound)); } catch { /* ignore */ }
      nav(me.landing, { replace: true });
    } catch (e) {
      if (e instanceof ApiError) {
        if (e.status === 423) setErr(e.message);
        else if (e.status === 429) setErr(`Too many tries. Wait ${e.retryAfter ?? 60} seconds and try again.`);
        else if (e.status === 401) setErr("The e-mail or password is not right." + ((e.details as any)?.attemptsLeft ? ` ${(e.details as any).attemptsLeft} tries left before the account locks for 15 minutes.` : ""));
        else setErr(e.message);
      } else setErr("We could not reach SafeNest. Check your connection.");
    } finally { setBusy(false); }
  };

  return (
    <div className="grid min-h-full lg:grid-cols-[1.1fr_1fr]">
      <section className="relative hidden overflow-hidden bg-[#0b0d10] text-white lg:flex lg:flex-col lg:justify-between p-12">
        <div aria-hidden className="pointer-events-none absolute -left-40 top-1/4 h-[520px] w-[520px] rounded-full opacity-60" style={{ background: "radial-gradient(circle, rgba(0,112,243,0.22), transparent 65%)" }} />
        <div className="relative"><Logo className="text-white text-lg" /></div>
        <div className="relative max-w-xl" data-enter>
          <motion.h1 initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, ease: [0.16, 1, 0.3, 1] }} className="text-[42px] font-semibold leading-[1.06] tracking-[-0.03em]">
            Home-safety monitoring for families and care teams.
          </motion.h1>
          <motion.p initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1, duration: 0.5 }} className="mt-4 text-lg text-white/75">
            A new alert reaches your screen in under one second, with the room it came from.
          </motion.p>
          <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.2, duration: 0.6, ease: [0.16, 1, 0.3, 1] }} className="mt-10">
            <LivePreview />
          </motion.div>
        </div>
        <p className="relative text-sm text-white/65">SafeNest · San José State University · CMPE 281 Group I · demo data</p>
      </section>

      <section className="flex items-center justify-center px-4 py-12">
        <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="w-full max-w-[400px]">
          <div className="lg:hidden mb-8"><Logo /></div>
          <h2 className="text-[28px] font-semibold tracking-[-0.02em] text-ink">Welcome back</h2>
          <p className="mt-1 text-muted">Sign in to your SafeNest account.</p>
          <form onSubmit={submit} className="mt-8 space-y-5" noValidate>
            <Field label="E-mail" htmlFor="email" error={fieldErr.email}>
              <Input id="email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} invalid={!!fieldErr.email} placeholder="name@example.com" />
            </Field>
            <Field label="Password" htmlFor="password" error={fieldErr.password}>
              <Input id="password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} invalid={!!fieldErr.password} />
            </Field>
            {err && <Notice tone="error">{err}</Notice>}
            <Button type="submit" size="lg" className="w-full" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</Button>
            <div className="flex items-center justify-between">
              <Button type="button" variant="link" onClick={() => setForgot(true)}>Forgot password?</Button>
              <span className="text-sm text-muted">Your role decides your home page.</span>
            </div>
          </form>
          <div className="mt-10 rounded-xl border border-dashed border-hairline-strong p-4">
            <p className="text-sm font-medium text-ink">Demo accounts</p>
            <p className="text-sm text-muted">Password for all: <code className="font-mono">SafeNest2026!</code></p>
            <div className="mt-3 flex flex-wrap gap-2">
              {DEMO.map((d) => (
                <Button key={d.email} type="button" variant="secondary" size="sm" onClick={() => { setEmail(d.email); setPassword("SafeNest2026!"); }}>{d.label}</Button>
              ))}
            </div>
          </div>
        </motion.div>
      </section>
      <ForgotDialog open={forgot} onOpenChange={setForgot} />
    </div>
  );
}

function ForgotDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (v: boolean) => void }) {
  const [email, setEmail] = React.useState("");
  const [sent, setSent] = React.useState(false);
  return (
    <Dialog open={open} onOpenChange={(v) => { onOpenChange(v); if (!v) setSent(false); }} title="Reset your password" description="We will e-mail you a link to choose a new password.">
      {sent ? (
        <Notice>If an account exists for {email}, a reset link is on its way. The link works for 30 minutes.</Notice>
      ) : (
        <form className="space-y-4" onSubmit={async (e) => { e.preventDefault(); try { await ApiClient.post("/auth/password/forgot", { email }); } catch { /* always the same answer */ } setSent(true); }}>
          <Field label="E-mail" htmlFor="fe"><Input id="fe" type="email" value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
          <Button type="submit" className="w-full">Send reset link</Button>
        </form>
      )}
    </Dialog>
  );
}

/** The product's own interface, live: a floor plan where the kitchen turns from Good to Concerning and the
 *  alert row slides in, looping every 3.2 s. Reduced motion shows the alert state still. */
function LivePreview() {
  const reduce = useReducedMotion();
  const [alarm, setAlarm] = React.useState(!!reduce);
  React.useEffect(() => {
    if (reduce) return;
    const t = setInterval(() => setAlarm((v) => !v), 1600);
    return () => clearInterval(t);
  }, [reduce]);
  const rooms = [
    { n: "Living room", x: 0, y: 0, w: 0.42, h: 0.55 }, { n: "Kitchen", x: 0.42, y: 0, w: 0.33, h: 0.55, hot: true },
    { n: "Bath", x: 0.75, y: 0, w: 0.25, h: 0.55 }, { n: "Bedroom", x: 0, y: 0.55, w: 0.5, h: 0.45 }, { n: "Hall", x: 0.5, y: 0.55, w: 0.5, h: 0.45 },
  ];
  const W = 460, H = 210;
  return (
    <div className="rounded-2xl bg-white/[0.04] p-4 ring-1 ring-white/10" role="img" aria-label="Preview: the kitchen of a home turns red and a glass-break alert appears">
      <div className="mb-3 flex items-center justify-between text-sm">
        <span className="font-medium text-white">Lopez home · floor 1</span>
        <motion.span key={alarm ? "a" : "b"} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }}
          className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[13px] font-medium"
          style={{ background: alarm ? "rgba(242,85,74,.16)" : "rgba(43,196,107,.14)", color: alarm ? "#ff8a80" : "#6fe0a0" }}>
          <svg width="10" height="10" viewBox="0 0 20 20">{alarm ? <polygon points="6,1 14,1 19,6 19,14 14,19 6,19 1,14 1,6" fill="#f2554a" /> : <circle cx="10" cy="10" r="8.5" fill="#2bc46b" />}</svg>
          {alarm ? "Concerning" : "Good"}
        </motion.span>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full">
        {rooms.map((r) => {
          const red = r.hot && alarm;
          return (
            <g key={r.n}>
              <motion.rect x={r.x * W + 3} y={r.y * H + 3} width={r.w * W - 6} height={r.h * H - 6} rx="8" initial={false}
                animate={{ fill: red ? "rgba(242,85,74,0.18)" : "rgba(255,255,255,0.03)", stroke: red ? "#f2554a" : "rgba(255,255,255,0.16)" }} transition={{ duration: 0.45 }} strokeWidth="1.5" />
              <text x={r.x * W + 14} y={r.y * H + 24} fontSize="13" fill="rgba(255,255,255,0.85)" fontFamily="Geist, sans-serif">{r.n}</text>
              {red && !reduce && <motion.rect x={r.x * W + 3} y={r.y * H + 3} width={r.w * W - 6} height={r.h * H - 6} rx="8" fill="none" stroke="#f2554a" strokeWidth="3"
                initial={{ opacity: 0.8 }} animate={{ opacity: 0 }} transition={{ duration: 1.2 }} />}
            </g>
          );
        })}
      </svg>
      <div className="mt-3 h-12 overflow-hidden">
        <motion.div initial={false} animate={{ opacity: alarm ? 1 : 0, x: alarm ? 0 : -16 }} transition={{ type: "spring", stiffness: 380, damping: 32 }}
          className="flex items-center gap-3 rounded-lg bg-white/[0.06] px-3 py-2.5 text-sm">
          <svg width="12" height="12" viewBox="0 0 20 20"><polygon points="6,1 14,1 19,6 19,14 14,19 6,19 1,14 1,6" fill="#f2554a" /></svg>
          <span className="font-medium text-white">Glass break</span><span className="text-white/70">Kitchen · just now</span>
          <span className="ml-auto rounded-md bg-white/10 px-2 py-0.5 text-[13px] text-white">Acknowledge</span>
        </motion.div>
      </div>
    </div>
  );
}
