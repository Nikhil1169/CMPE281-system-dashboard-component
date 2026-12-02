// AuthStore (Fig. 8): user, role, tokens. Tokens survive a reload in localStorage (wrapped: storage may be blocked).
import { create } from "zustand";
import type { Me, User } from "@/api/types";

const KEY = "safenest.auth";
function load(): { accessToken: string | null; refreshToken: string | null; user: User | null } {
  try {
    const raw = localStorage.getItem(KEY);
    if (raw) return JSON.parse(raw);
  } catch { /* storage unavailable */ }
  return { accessToken: null, refreshToken: null, user: null };
}
function save(v: unknown) {
  try { if (v) localStorage.setItem(KEY, JSON.stringify(v)); else localStorage.removeItem(KEY); } catch { /* ignore */ }
}

interface AuthState {
  accessToken: string | null;
  refreshToken: string | null;
  user: User | null;
  me: Me | null;
  setTokens: (a: string, r: string, u: User) => void;
  setMe: (m: Me) => void;
  clear: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  ...load(),
  me: null,
  setTokens: (accessToken, refreshToken, user) => {
    save({ accessToken, refreshToken, user });
    set({ accessToken, refreshToken, user });
  },
  setMe: (me) => set({ me, user: me.user }),
  clear: () => { save(null); set({ accessToken: null, refreshToken: null, user: null, me: null }); },
}));
