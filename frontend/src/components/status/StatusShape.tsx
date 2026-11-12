import type { Severity, Status } from "@/api/types";
import { SEVERITY, STATUS, cn } from "@/lib/status";

type Shape = "octagon" | "triangle" | "circle" | "ring" | "diamond";

export function Shape({ shape, color, size = 14, className }: { shape: Shape; color: string; size?: number; className?: string }) {
  const s = size;
  return (
    <svg width={s} height={s} viewBox="0 0 20 20" aria-hidden className={cn("shrink-0", className)}>
      {shape === "octagon" && <polygon className="shape" points="6,1 14,1 19,6 19,14 14,19 6,19 1,14 1,6" fill={color} />}
      {shape === "triangle" && <polygon className="shape" points="10,1.5 19,18 1,18" fill={color} />}
      {shape === "circle" && <circle className="shape" cx="10" cy="10" r="8.5" fill={color} />}
      {shape === "ring" && <circle className="shape" cx="10" cy="10" r="7" fill="none" stroke={color} strokeWidth="3" />}
      {shape === "diamond" && <polygon className="shape" points="10,1 19,10 10,19 1,10" fill={color} />}
    </svg>
  );
}

/** Status badge: shape + word, never color alone. */
export function StatusBadge({ status, size = "md", className }: { status: Status; size?: "sm" | "md" | "lg"; className?: string }) {
  const m = STATUS[status];
  return (
    <span
      className={cn("inline-flex items-center gap-1.5 rounded-full font-medium whitespace-nowrap",
        size === "sm" ? "px-2 py-0.5 text-[13px]" : size === "lg" ? "px-3 py-1 text-base" : "px-2.5 py-0.5 text-sm", className)}
      style={{ background: m.soft, color: m.ink }}
    >
      <Shape shape={m.shape} color={m.color} size={size === "lg" ? 14 : 11} />
      {m.word}
    </span>
  );
}

export function SeverityBadge({ severity, className }: { severity: Severity; className?: string }) {
  const m = SEVERITY[severity];
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[13px] font-medium", className)} style={{ background: m.soft, color: m.ink }}>
      <Shape shape={m.shape} color={m.color} size={10} />
      {m.word}
    </span>
  );
}
