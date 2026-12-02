// One status system for pins, rooms, badges and chart slices (paper 5.1): color is never alone;
// every status has a word and a shape (octagon red, triangle yellow, filled circle green, hollow circle gray).
import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import type { Severity, Status } from "@/api/types";

export const cn = (...v: ClassValue[]) => twMerge(clsx(v));

export const STATUS: Record<Status, { word: string; long: string; color: string; ink: string; soft: string; shape: "octagon" | "triangle" | "circle" | "ring" }> = {
  red: { word: "Concerning", long: "Something needs attention now", color: "var(--red)", ink: "var(--red-ink)", soft: "var(--red-soft)", shape: "octagon" },
  yellow: { word: "Warning", long: "Check when you can", color: "var(--yellow)", ink: "var(--yellow-ink)", soft: "var(--yellow-soft)", shape: "triangle" },
  green: { word: "Good", long: "All is well", color: "var(--green)", ink: "var(--green-ink)", soft: "var(--green-soft)", shape: "circle" },
  gray: { word: "No data", long: "Inactive or data unavailable", color: "var(--gray)", ink: "var(--gray-ink)", soft: "var(--gray-soft)", shape: "ring" },
};
export const STATUS_ORDER: Status[] = ["red", "yellow", "green", "gray"];

// Severity colors follow the status colors: emergency = concerning, security/safety = warning tones, info = neutral.
export const SEVERITY: Record<Severity, { word: string; color: string; ink: string; soft: string; shape: "octagon" | "triangle" | "diamond" | "circle" }> = {
  emergency: { word: "Emergency", color: "var(--red)", ink: "var(--red-ink)", soft: "var(--red-soft)", shape: "octagon" },
  security: { word: "Security", color: "var(--orange)", ink: "var(--orange-ink)", soft: "var(--yellow-soft)", shape: "diamond" },
  safety: { word: "Safety", color: "var(--yellow)", ink: "var(--yellow-ink)", soft: "var(--yellow-soft)", shape: "triangle" },
  info: { word: "Info", color: "var(--gray)", ink: "var(--gray-ink)", soft: "var(--gray-soft)", shape: "circle" },
};
export const SEVERITY_ORDER: Severity[] = ["emergency", "security", "safety", "info"];

export const TYPE_SEVERITY: Record<string, Severity> = {
  glass_break: "emergency", fall: "emergency", smoke_alarm: "emergency", scream: "emergency",
  door_forced: "security", window_open: "security", unknown_voice: "security",
  water_leak: "safety", no_motion: "safety", stove_on: "safety", cough: "info", door: "info", tv_loud: "info",
};

// Alert types keep one fixed color everywhere: a hue step of their severity color.
const TYPE_COLORS: Record<string, string> = {
  glass_break: "#d92d20", fall: "#b42318", smoke_alarm: "#f04438", scream: "#912018",
  door_forced: "#e5700b", window_open: "#c4540a", unknown_voice: "#f79009",
  water_leak: "#e8a317", no_motion: "#c38b0f", stove_on: "#f5b83d",
  cough: "#8f8f8f", door: "#6b6b6b", tv_loud: "#b0b0b0",
};
const ROOM_PALETTE = ["#4f6bed", "#0e9384", "#7a5af8", "#c11574", "#3b7c0f", "#b54708", "#155b75", "#6941c6", "#344054", "#cf6679"];

export function colorForKey(groupBy: string, key: string, i = 0): string {
  if (groupBy === "severity") return (SEVERITY as any)[key]?.color ?? "var(--gray)";
  if (groupBy === "type") return TYPE_COLORS[key] ?? ROOM_PALETTE[i % ROOM_PALETTE.length];
  return ROOM_PALETTE[Math.abs(hash(key)) % ROOM_PALETTE.length];
}
function hash(s: string) { let h = 0; for (const c of s) h = (h * 31 + c.charCodeAt(0)) | 0; return h; }

export const labelOf = (k: string) => k.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());

export const ALERT_STATUS_WORD: Record<string, string> = {
  new: "New", notified: "New", escalated: "Escalated", acknowledged: "Acknowledged", resolved: "Resolved", false_alarm: "False alarm",
};

export function timeAgo(iso?: string | null): string {
  if (!iso) return "—";
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return `${Math.round(s)} s ago`;
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} d ago`;
}
export const fmtTime = (iso: string, tz = "America/Los_Angeles") =>
  new Date(iso).toLocaleString("en-US", { timeZone: tz, month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
