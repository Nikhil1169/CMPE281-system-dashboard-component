import "@testing-library/jest-dom/vitest";
// jsdom has no ResizeObserver (Recharts ResponsiveContainer uses it)
class RO { observe() {} unobserve() {} disconnect() {} }
(globalThis as unknown as { ResizeObserver: unknown }).ResizeObserver ??= RO;
