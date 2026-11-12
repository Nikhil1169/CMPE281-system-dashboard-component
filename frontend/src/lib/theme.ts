// Light and dark themes (paper 5.1). The choice is saved in the preferences (A8) and cached locally.
export function applyTheme(t: "light" | "dark") {
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem("safenest.theme", t); } catch { /* ignore */ }
}
export function initialTheme(): "light" | "dark" {
  try {
    const t = localStorage.getItem("safenest.theme");
    if (t === "light" || t === "dark") return t;
  } catch { /* ignore */ }
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}
