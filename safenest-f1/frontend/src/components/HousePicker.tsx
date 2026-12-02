// Choose which home a page shows. Owners with one home never see it; staff and device team pick from
// the homes they may see (same scope as the map).
import { useSearchParams } from "react-router-dom";
import { useMarkers, useMe } from "@/hooks/api";
import { Select } from "@/components/ui";

export function useHouseChoice(fixed?: string) {
  const [sp, setSp] = useSearchParams();
  const { data: me } = useMe();
  const fromUrl = sp.get("house") ?? undefined;
  const fallback = me?.preferences?.defaultHouseId ?? me?.houseIds?.[0] ?? (me?.role === "staff" ? "H-1042" : undefined);
  const houseId = fixed ?? fromUrl ?? fallback;
  const setHouseId = (h: string) => { const n = new URLSearchParams(sp); n.set("house", h); setSp(n, { replace: true }); };
  return { houseId, setHouseId, me };
}

export function HousePicker({ value, onChange, allowAll = false }: { value?: string; onChange: (h: string) => void; allowAll?: boolean }) {
  const { data } = useMarkers([], "");
  const { data: me } = useMe();
  const items = data?.items ?? [];
  if (me?.role === "owner" && items.length <= 1 && !allowAll) return null;
  return (
    <Select aria-label="Choose a home" value={value ?? ""} onChange={(e) => onChange(e.target.value)} className="min-w-64">
      {allowAll && <option value="all">All homes</option>}
      {items.map((h) => <option key={h.houseId} value={h.houseId}>{h.name} · {h.houseId}</option>)}
    </Select>
  );
}
