import { X } from "lucide-react";
import { useState } from "react";

const KEYS = ["7", "8", "9", "÷", "4", "5", "6", "×", "1", "2", "3", "−", "0", ".", "=", "+"];

/** Safe arithmetic without eval: shunting-yard over + − × ÷ and parentheses. */
export function evaluate(expr: string): number {
  const tokens = expr.replace(/×/g, "*").replace(/÷/g, "/").replace(/−/g, "-").match(/\d*\.?\d+|[-+*/()]/g) ?? [];
  const out: Array<number | string> = [];
  const ops: string[] = [];
  const prec: Record<string, number> = { "+": 1, "-": 1, "*": 2, "/": 2 };
  let prev: string | null = null;
  for (const t of tokens) {
    if (/\d/.test(t)) out.push(Number(t));
    else if (t === "(") ops.push(t);
    else if (t === ")") { while (ops.length && ops.at(-1) !== "(") out.push(ops.pop()!); ops.pop(); }
    else {
      if (t === "-" && (prev === null || prev in prec || prev === "(")) { out.push(0); }
      while (ops.length && ops.at(-1)! in prec && prec[ops.at(-1)!]! >= prec[t]!) out.push(ops.pop()!);
      ops.push(t);
    }
    prev = t;
  }
  while (ops.length) out.push(ops.pop()!);
  const st: number[] = [];
  for (const t of out) {
    if (typeof t === "number") { st.push(t); continue; }
    const b = st.pop(), a = st.pop();
    if (a === undefined || b === undefined) throw new Error("Incomplete");
    st.push(t === "+" ? a + b : t === "-" ? a - b : t === "*" ? a * b : a / b);
  }
  if (st.length !== 1 || !Number.isFinite(st[0])) throw new Error("Invalid");
  return Math.round(st[0]! * 1e10) / 1e10;
}

/** The basic calculator permitted in most papers. No memory between questions beyond the display. */
export function Calculator({ onClose }: { onClose: () => void }) {
  const [expr, setExpr] = useState("");
  const [result, setResult] = useState<string | null>(null);
  const press = (k: string) => {
    if (k === "=") {
      try { const r = String(evaluate(expr)); setResult(r); setExpr(r); } catch { setResult("Error"); }
      return;
    }
    setResult(null);
    setExpr((e) => (e + k).slice(0, 40));
  };
  return (
    <div role="dialog" aria-label="Calculator" className="fixed bottom-6 right-6 z-40 w-72 rounded-2xl border border-border bg-surface p-3 shadow-[var(--shadow-raised)]"
      onKeyDown={(e) => {
        if (/^[\d.+\-*/()]$/.test(e.key)) press(e.key.replace("*", "×").replace("/", "÷").replace("-", "−"));
        else if (e.key === "Enter" || e.key === "=") { e.preventDefault(); press("="); }
        else if (e.key === "Backspace") setExpr((x) => x.slice(0, -1));
        else if (e.key === "Escape") onClose();
      }}>
      <div className="mb-2 flex items-center justify-between"><span className="text-sm font-semibold">Calculator</span>
        <button type="button" onClick={onClose} aria-label="Close calculator" className="grid size-8 place-items-center rounded-md hover:bg-surface-muted"><X aria-hidden className="size-4" /></button></div>
      <output aria-live="polite" tabIndex={0} className="mb-2 block min-h-14 rounded-lg bg-surface-muted px-3 py-2 text-right font-mono text-2xl tabular-nums break-all">{result ?? (expr || "0")}</output>
      <div className="grid grid-cols-4 gap-1.5">
        <button type="button" onClick={() => { setExpr(""); setResult(null); }} className="col-span-2 h-11 rounded-lg bg-danger-soft font-semibold text-danger">Clear</button>
        <button type="button" onClick={() => setExpr((x) => x + "(")} className="h-11 rounded-lg bg-surface-muted font-semibold">(</button>
        <button type="button" onClick={() => setExpr((x) => x + ")")} className="h-11 rounded-lg bg-surface-muted font-semibold">)</button>
        {KEYS.map((k) => (
          <button key={k} type="button" onClick={() => press(k)} className={`h-11 rounded-lg text-lg font-semibold ${k === "=" ? "bg-primary text-on-primary" : /\d|\./.test(k) ? "border border-border bg-surface hover:bg-surface-muted" : "bg-surface-muted hover:bg-surface-sunken"}`}>{k}</button>
        ))}
      </div>
    </div>
  );
}
