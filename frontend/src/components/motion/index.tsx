// Motion helpers: number ticker (counts up/down when a value changes), page transition, stagger.
// Only transform and opacity are animated; prefers-reduced-motion turns movement off.
import * as React from "react";
import { animate, motion, useReducedMotion, type Variants } from "motion/react";

export function NumberTicker({ value, className, format }: { value: number; className?: string; format?: (n: number) => string }) {
  const ref = React.useRef<HTMLSpanElement>(null);
  const prev = React.useRef(0);
  const reduce = useReducedMotion();
  React.useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const f = format ?? ((n: number) => Math.round(n).toLocaleString());
    if (reduce) { el.textContent = f(value); prev.current = value; return; }
    const ctl = animate(prev.current, value, { duration: 0.8, ease: [0.16, 1, 0.3, 1], onUpdate: (v) => { el.textContent = f(v); } });
    prev.current = value;
    return () => ctl.stop();
  }, [value, reduce, format]);
  return <span ref={ref} className={className} aria-live="polite">{(format ?? ((n: number) => Math.round(n).toLocaleString()))(value)}</span>;
}

export function Page({ children }: { children: React.ReactNode }) {
  const reduce = useReducedMotion();
  return (
    <motion.div initial={reduce ? false : { opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}>
      {children}
    </motion.div>
  );
}

export const stagger: Variants = { show: { transition: { staggerChildren: 0.05 } } };
export const rise: Variants = { hidden: { opacity: 0, y: 10 }, show: { opacity: 1, y: 0, transition: { duration: 0.3, ease: [0.16, 1, 0.3, 1] } } };

export function Stagger({ children, className }: { children: React.ReactNode; className?: string }) {
  return <motion.div className={className} variants={stagger} initial="hidden" animate="show">{children}</motion.div>;
}
export function Rise({ children, className }: { children: React.ReactNode; className?: string }) {
  return <motion.div className={className} variants={rise}>{children}</motion.div>;
}

/** Aceternity-style spotlight card: a soft glow follows the pointer (opacity + transform only). */
export function SpotlightCard({ children, className, glow = "var(--accent)" }: { children: React.ReactNode; className?: string; glow?: string }) {
  const ref = React.useRef<HTMLDivElement>(null);
  const [pos, setPos] = React.useState({ x: 0, y: 0, o: 0 });
  return (
    <div ref={ref} className={"relative overflow-hidden " + (className ?? "")}
      onPointerMove={(e) => { const r = ref.current!.getBoundingClientRect(); setPos({ x: e.clientX - r.left, y: e.clientY - r.top, o: 1 }); }}
      onPointerLeave={() => setPos((p) => ({ ...p, o: 0 }))}>
      <div aria-hidden className="pointer-events-none absolute h-56 w-56 rounded-full transition-opacity duration-300"
        style={{ opacity: pos.o * 0.14, transform: `translate(${pos.x - 112}px, ${pos.y - 112}px)`, background: `radial-gradient(circle, ${glow} 0%, transparent 70%)` }} />
      {children}
    </div>
  );
}
