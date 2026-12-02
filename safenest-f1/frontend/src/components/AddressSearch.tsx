// Address field with suggestions (F1.5 data sheet): type a street address, pick a suggestion, and the page fills
// city, state, ZIP and the map pin. A WAI-ARIA combobox: arrows move, Enter picks, Escape closes.
import * as React from "react";
import { MapPin } from "lucide-react";
import { ApiClient } from "@/api/ApiClient";
import { Input } from "@/components/ui";
import { cn } from "@/lib/status";

export interface GeoAddress { label: string; addressLine: string; city: string; state: string; zip: string; lat: number; lng: number; exact: boolean }

export const geo = {
  search: (q: string) => ApiClient.get<{ items: GeoAddress[]; source: string }>("/geo/search", { q }),
  reverse: (lat: number, lng: number) => ApiClient.get<{ item: GeoAddress | null; source: string }>("/geo/reverse", { lat, lng }),
};

export function AddressSearch({ id, value, onChange, onPick, invalid, placeholder }: {
  id: string; value: string; onChange: (v: string) => void; onPick: (a: GeoAddress) => void; invalid?: boolean; placeholder?: string;
}) {
  const [items, setItems] = React.useState<GeoAddress[]>([]);
  const [open, setOpen] = React.useState(false);
  const [state, setState] = React.useState<"idle" | "loading" | "done" | "error">("idle");
  const [active, setActive] = React.useState(-1);
  const typed = React.useRef(false);          // only look up what the user typed, not what a pick or the pin wrote
  const seq = React.useRef(0);
  const listId = `${id}-list`;

  React.useEffect(() => {
    if (!typed.current) return;
    const q = value.trim();
    if (q.length < 3) { setItems([]); setOpen(false); setState("idle"); return; }
    const n = ++seq.current;
    setState("loading"); setOpen(true);
    const t = setTimeout(async () => {
      try {
        const r = await geo.search(q);
        if (n !== seq.current) return;
        setItems(r.items); setActive(r.items.length ? 0 : -1); setState("done");
      } catch { if (n === seq.current) { setItems([]); setState("error"); } }
    }, 300);
    return () => clearTimeout(t);
  }, [value]);

  const pick = (a: GeoAddress) => { typed.current = false; seq.current++; setOpen(false); setItems([]); setState("idle"); onPick(a); };

  const onKey = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (!open) { if (e.key === "ArrowDown" && items.length) { setOpen(true); e.preventDefault(); } return; }
    if (e.key === "ArrowDown") { e.preventDefault(); setActive((i) => Math.min(items.length - 1, i + 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive((i) => Math.max(0, i - 1)); }
    else if (e.key === "Enter" && active >= 0 && items[active]) { e.preventDefault(); pick(items[active]); }
    else if (e.key === "Escape") { e.preventDefault(); setOpen(false); }
  };

  return (
    <div className="relative">
      <Input id={id} value={value} invalid={invalid} placeholder={placeholder} autoComplete="off"
        role="combobox" aria-expanded={open} aria-controls={listId} aria-autocomplete="list"
        aria-activedescendant={open && active >= 0 ? `${listId}-${active}` : undefined}
        onChange={(e) => { typed.current = true; onChange(e.target.value); }}
        onKeyDown={onKey} onBlur={() => setOpen(false)} onFocus={() => { if (items.length) setOpen(true); }} />
      {open && (
        <div className="absolute inset-x-0 top-full z-[1000] mt-1.5 rounded-xl bg-surface p-1.5 shadow-pop">
          <ul id={listId} role="listbox" aria-label="Matching addresses">
            {items.map((a, i) => (
              <li key={a.label} id={`${listId}-${i}`} role="option" aria-selected={i === active}
                onMouseDown={(e) => e.preventDefault()} onClick={() => pick(a)} onMouseEnter={() => setActive(i)}
                className={cn("flex min-h-11 cursor-pointer items-center gap-3 rounded-lg px-3 py-2", i === active && "bg-surface-2")}>
                <MapPin size={16} className="shrink-0 text-muted" aria-hidden />
                <span className="min-w-0">
                  <span className="block truncate text-[15px] text-ink">{a.addressLine}</span>
                  <span className="block truncate text-sm text-muted">{[a.city, `${a.state} ${a.zip}`.trim()].filter(Boolean).join(", ")}</span>
                </span>
              </li>
            ))}
          </ul>
          {state === "loading" && !items.length && <p className="px-3 py-2.5 text-sm text-muted" role="status">Looking up addresses…</p>}
          {state === "done" && !items.length && <p className="px-3 py-2.5 text-sm text-muted" role="status">No match. Keep typing, or place the home on the map below.</p>}
          {state === "error" && <p className="px-3 py-2.5 text-sm text-muted" role="status">Address lookup is unavailable. Type the address and place the home on the map.</p>}
          {items.length > 0 && <p className="border-t border-hairline px-3 pb-1 pt-2 text-sm text-muted">Addresses from OpenStreetMap</p>}
        </div>
      )}
    </div>
  );
}
