// Password reset (A6): new password of at least 10 characters; expired link -> 410.
import * as React from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ApiClient, ApiError } from "@/api/ApiClient";
import { Button, Field, Input, Notice } from "@/components/ui";
import { Logo } from "@/components/layout/AppShell";

export default function ResetPage() {
  const [sp] = useSearchParams();
  const [pw, setPw] = React.useState("");
  const [msg, setMsg] = React.useState<{ tone: "info" | "error"; text: string } | null>(null);
  const [done, setDone] = React.useState(false);
  return (
    <div className="flex min-h-full items-center justify-center px-4">
      <div className="w-full max-w-sm space-y-6">
        <Logo />
        <h1 className="text-2xl font-semibold text-ink">Choose a new password</h1>
        {done ? (
          <><Notice>Your password was changed. You can sign in now.</Notice><Button asChild><Link to="/login">Go to sign in</Link></Button></>
        ) : (
          <form className="space-y-4" onSubmit={async (e) => {
            e.preventDefault();
            try { await ApiClient.post("/auth/password/reset", { resetToken: sp.get("token"), newPassword: pw }); setDone(true); }
            catch (err) { setMsg({ tone: "error", text: err instanceof ApiError ? err.message : "Something went wrong" }); }
          }}>
            <Field label="New password" htmlFor="np" hint="At least 10 characters."><Input id="np" type="password" value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
            {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}
            <Button type="submit" className="w-full">Save password</Button>
          </form>
        )}
      </div>
    </div>
  );
}
