import { post } from "@assess/api-client";
import { Alert, Button, Card } from "@assess/ui";
import { useMutation } from "@tanstack/react-query";
import { KeyRound, MonitorCheck } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router";
import { type Admission, clientId, examAuth } from "../lib/auth";
import { message } from "../lib/errors";
import { Frame } from "./Frame";

const clean = (s: string) => s.toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 12);
const grouped = (s: string) => s.replace(/(.{4})(?=.)/g, "$1-");

/**
 * Candidates sign in with the one-time token the invigilator gives them at their seat (FR-AP-EX-05).
 * The token works once, on one computer, for this session only.
 */
export function StartPage() {
  const nav = useNavigate();
  const admission = examAuth((s) => s.admission);
  const [token, setToken] = useState("");
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => input.current?.focus(), []);
  const m = useMutation({
    mutationFn: () => post<Admission>("/exam/auth/token", { token: grouped(token), client_id: clientId() }),
    onSuccess: (a) => { examAuth.getState().set(a); nav("/exam"); },
  });
  if (admission && admission.status !== "submitted") return <Navigate to="/exam" replace />;
  return (
    <Frame aside={<Link to="/check" className="inline-flex items-center gap-1.5 hover:text-text"><MonitorCheck aria-hidden className="size-4" />Workstation check</Link>}>
      <h1 className="text-3xl font-semibold tracking-tight">Start your exam</h1>
      <p className="mt-2 text-muted">Type the exam token from the slip the invigilator gave you. Check that your name appears on the next screen before you begin.</p>
      <Card className="mt-8 p-6">
        <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (clean(token).length >= 8) m.mutate(); }}>
          <label htmlFor="token" className="text-sm font-medium">Exam token</label>
          <div className="relative">
            <KeyRound aria-hidden className="pointer-events-none absolute left-4 top-1/2 size-5 -translate-y-1/2 text-subtle" />
            <input ref={input} id="token" autoComplete="off" spellCheck={false} inputMode="text" aria-describedby="token-help"
              value={grouped(clean(token))} onChange={(e) => setToken(clean(e.target.value))} placeholder="ABCD-EFGH"
              className="h-16 w-full rounded-[var(--radius-control)] border-2 border-border-strong bg-surface pl-12 pr-4 font-mono text-2xl tracking-[0.2em] uppercase outline-none focus:border-primary" />
          </div>
          <p id="token-help" className="text-sm text-muted">Letters and numbers only. Dashes are added for you.</p>
          {m.isError && <Alert tone="danger">{message(m.error)}</Alert>}
          <Button type="submit" size="lg" loading={m.isPending} disabled={clean(token).length < 8}>Continue</Button>
        </form>
      </Card>
      <p className="mt-6 text-sm text-subtle">Lost your slip or the token does not work? Raise your hand. The invigilator can issue a new one.</p>
    </Frame>
  );
}
