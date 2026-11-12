// Connects live events to cached queries: only the data of the affected house is reloaded,
// so a live event changes only the affected pin, room or row and never moves the page.
import { useEffect } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { LiveClient } from "@/api/LiveClient";
import { useAuthStore } from "@/store/AuthStore";
import { labelOf } from "@/lib/status";

export function useLiveSync() {
  const qc = useQueryClient();
  const token = useAuthStore((s) => s.accessToken);
  const role = useAuthStore((s) => s.user?.role);

  useEffect(() => {
    if (!token) return;
    LiveClient.connect();
    if (role === "staff") LiveClient.subscribe(["system"]);
    let statsTimer: ReturnType<typeof setTimeout> | null = null;
    const off = LiveClient.onEvent((ev) => {
      const d = ev.data as Record<string, any>;
      const h = d.houseId as string | undefined;
      if (ev.type === "alert.created" || ev.type === "alert.updated") {
        qc.invalidateQueries({ queryKey: ["alerts"] });
        qc.invalidateQueries({ queryKey: ["alert", d.alertId] });
        if (h) {
          qc.invalidateQueries({ queryKey: ["owner", h] });
          qc.invalidateQueries({ queryKey: ["floorplan", h] });
        }
        if (statsTimer) clearTimeout(statsTimer);
        statsTimer = setTimeout(() => qc.invalidateQueries({ queryKey: ["alertStats"] }), 400);
        if (ev.type === "alert.created") {
          const fn = d.severity === "emergency" ? toast.error : d.severity === "info" ? toast.info : toast.warning;
          fn(`${labelOf(d.type)} · ${h}`, { description: `New ${d.severity} alert`, id: d.alertId });
          playSound(d.severity);
        }
      } else if (ev.type === "device.state") {
        if (h) {
          qc.invalidateQueries({ queryKey: ["floorplan", h] });
          qc.invalidateQueries({ queryKey: ["devices", h] });
          qc.invalidateQueries({ queryKey: ["profile", h] });
        }
      } else if (ev.type === "house.status") {
        if (h) qc.invalidateQueries({ queryKey: ["owner", h] });
        qc.invalidateQueries({ queryKey: ["admin"] });
      } else if (ev.type === "report.ready") {
        qc.invalidateQueries({ queryKey: ["reports"] });
        toast.success(`Report ${d.jobId} is ${d.status}`);
      } else if (ev.type === "stats.tick") {
        qc.setQueryData(["tick"], d);
      }
    });
    return () => { off(); };
  }, [token, role, qc]);
}

// Red alerts also play a sound if the user has switched it on in the preferences (5.7).
function playSound(severity: string) {
  if (severity !== "emergency") return;
  try {
    const me = JSON.parse(sessionStorage.getItem("safenest.sound") ?? "false");
    if (!me) return;
    const ctx = new AudioContext();
    const o = ctx.createOscillator();
    const g = ctx.createGain();
    o.frequency.value = 880;
    g.gain.setValueAtTime(0.15, ctx.currentTime);
    g.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.6);
    o.connect(g).connect(ctx.destination);
    o.start();
    o.stop(ctx.currentTime + 0.6);
  } catch { /* audio not allowed */ }
}
