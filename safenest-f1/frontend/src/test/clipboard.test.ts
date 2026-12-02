// Copy on plain HTTP (the EC2 demo): navigator.clipboard is missing, so the text-area fallback must copy.
import { afterEach, describe, expect, it, vi } from "vitest";
import { copyText } from "@/lib/clipboard";

const secure = (v: boolean) => Object.defineProperty(window, "isSecureContext", { value: v, configurable: true });

describe("copyText", () => {
  afterEach(() => vi.restoreAllMocks());

  it("uses the clipboard API on a secure page", async () => {
    secure(true);
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    expect(await copyText("http://x/care/1")).toBe(true);
    expect(writeText).toHaveBeenCalledWith("http://x/care/1");
  });

  it("falls back to execCommand on plain HTTP and leaves no text area behind", async () => {
    secure(false);
    const exec = vi.fn().mockReturnValue(true);
    Object.defineProperty(document, "execCommand", { value: exec, configurable: true });
    expect(await copyText("http://3.87.221.38/care/1")).toBe(true);
    expect(exec).toHaveBeenCalledWith("copy");
    expect(document.querySelector("textarea")).toBeNull();
  });

  it("reports a refusal", async () => {
    secure(false);
    Object.defineProperty(document, "execCommand", { value: () => false, configurable: true });
    expect(await copyText("x")).toBe(false);
  });
});
