import { API_PREFIX, get, post } from "@assess/api-client";
import { Alert, Button, Card, Input } from "@assess/ui";
import { cx } from "@assess/utils";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowLeft, CheckCircle2, CircleAlert, Loader2, XCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { message } from "../lib/errors";
import { Frame } from "./Frame";

interface Check { ok: boolean; value: string; warn?: boolean }
type Checks = Record<string, Check>;
const LABELS: Record<string, string> = {
  browser: "Browser", crypto: "Secure paper decryption", storage: "Local answer storage", screen: "Screen size",
  fullscreen: "Full screen", network: "Server connection", clock: "Clock",
};
const KEY = "assess.exam.workstation";

async function runChecks(): Promise<Checks> {
  const c: Checks = {};
  const ua = navigator.userAgent;
  const m = ua.match(/(Chrome|Firefox|Edg|Version)\/(\d+)/);
  c.browser = { ok: !!m && Number(m[2]) >= 100, value: m ? `${m[1] === "Version" ? "Safari" : m[1]} ${m[2]}` : "Unknown" };
  c.crypto = { ok: !!crypto?.subtle, value: crypto?.subtle ? "Available" : "Not available (needs HTTPS)" };
  try { localStorage.setItem("assess.probe", "1"); localStorage.removeItem("assess.probe"); c.storage = { ok: true, value: "Available" }; } catch { c.storage = { ok: false, value: "Blocked" }; }
  c.screen = { ok: screen.width >= 1024 && screen.height >= 700, value: `${screen.width} × ${screen.height}` };
  c.fullscreen = { ok: "requestFullscreen" in document.documentElement, value: "requestFullscreen" in document.documentElement ? "Supported" : "Not supported" };
  const t0 = performance.now();
  try {
    const res = await fetch(`${API_PREFIX}/config`, { cache: "no-store" });
    const ms = Math.round(performance.now() - t0);
    c.network = { ok: res.ok && ms < 1500, warn: ms > 400, value: `${ms} ms` };
    const server = res.headers.get("Date");
    if (server) {
      const skew = Math.round((Date.now() - new Date(server).getTime()) / 1000);
      c.clock = { ok: Math.abs(skew) < 120, warn: Math.abs(skew) > 30, value: skew === 0 ? "In step with the server" : `${Math.abs(skew)} s ${skew > 0 ? "ahead" : "behind"}` };
    }
  } catch {
    c.network = { ok: false, value: "No connection" };
  }
  return c;
}

/**
 * Workstation readiness (FR-AP-EX-06). Lab technicians run it on every computer before a session;
 * results go to the exam officer's readiness grid on the session page.
 */
export function ReadinessPage() {
  const [params] = useSearchParams();
  const [ws, setWs] = useState(() => params.get("ws") ?? (() => { try { return localStorage.getItem(KEY) ?? ""; } catch { return ""; } })());
  const [checks, setChecks] = useState<Checks | null>(null);
  useEffect(() => { void runChecks().then(setChecks); }, []);
  const station = useQuery({ queryKey: ["ws", ws], queryFn: () => get<{ id: string; label: string; seat_no: string | null; venue: string }>(`/exam/workstations/${ws}`), enabled: /^[0-9a-f-]{36}$/i.test(ws), retry: false });
  const send = useMutation({
    mutationFn: () => post<{ workstation: string; ok: boolean; checked_at: string }>("/exam/readiness", { workstation_id: ws, checks }),
    onSuccess: () => { try { localStorage.setItem(KEY, ws); } catch { /* optional */ } },
  });
  const allOk = checks && Object.values(checks).every((c) => c.ok);
  return (
    <Frame wide aside={<Link to="/" className="inline-flex items-center gap-1.5 hover:text-text"><ArrowLeft aria-hidden className="size-4" />Exam start</Link>}>
      <h1 className="text-3xl font-semibold tracking-tight">Workstation check</h1>
      <p className="mt-2 max-w-2xl text-muted">Run this on each lab computer before the session. The results are sent to the exam officer, who sees which seats are ready.</p>
      <div className="mt-8 grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
        <Card className="p-0">
          <ul className="divide-y divide-border">
            {Object.keys(LABELS).map((k) => {
              const c = checks?.[k];
              return (
                <li key={k} className="flex items-center gap-4 px-5 py-4">
                  {!checks ? <Loader2 aria-hidden className="size-5 animate-spin text-subtle" /> : !c ? <CircleAlert aria-hidden className="size-5 text-subtle" /> : c.ok ? (c.warn ? <CircleAlert aria-hidden className="size-5 text-warning" /> : <CheckCircle2 aria-hidden className="size-5 text-success" />) : <XCircle aria-hidden className="size-5 text-danger" />}
                  <span className="flex-1 font-medium">{LABELS[k]}</span>
                  <span className={cx("text-sm tabular-nums", c && !c.ok ? "font-medium text-danger" : "text-muted")}>{c?.value ?? (checks ? "Not measured" : "Checking…")}</span>
                </li>
              );
            })}
          </ul>
        </Card>
        <Card className="flex flex-col gap-3 p-5">
          <h2 className="font-semibold">Send to the exam officer</h2>
          <label className="text-sm font-medium" htmlFor="ws">Workstation ID</label>
          <Input id="ws" value={ws} onChange={(e) => setWs(e.target.value.trim())} placeholder="From the label on the computer" className="font-mono text-sm" />
          {station.data && <p className="text-sm text-muted">{station.data.label} · {station.data.venue}{station.data.seat_no ? ` · seat ${station.data.seat_no}` : ""}</p>}
          {station.isError && <Alert tone="warning">{message(station.error)}</Alert>}
          {send.isError && <Alert tone="danger">{message(send.error)}</Alert>}
          {send.data && <Alert tone={send.data.ok ? "success" : "warning"}>{send.data.ok ? `${send.data.workstation} is ready.` : `${send.data.workstation} has problems. The exam officer can see which.`}</Alert>}
          <Button disabled={!checks || !station.data} loading={send.isPending} onClick={() => send.mutate()}>Send results</Button>
          <Button variant="secondary" onClick={() => { setChecks(null); void runChecks().then(setChecks); }}>Check again</Button>
          {checks && <p className={cx("text-sm", allOk ? "text-success" : "text-warning")}>{allOk ? "Everything needed for the exam works." : "Fix the items in red before the session."}</p>}
        </Card>
      </div>
    </Frame>
  );
}
