import { GraduationCap } from "lucide-react";
import type { ReactNode } from "react";

/** The lab screen frame: calm, high contrast, nothing to click that is not part of the exam. */
export function Frame({ children, aside, wide = false }: { children: ReactNode; aside?: ReactNode; wide?: boolean }) {
  return (
    <div className="min-h-dvh bg-canvas">
      <header className="flex items-center gap-3 border-b border-border bg-surface px-6 py-3">
        <span className="grid size-9 place-items-center rounded-lg bg-primary text-white"><GraduationCap aria-hidden className="size-5" /></span>
        <span className="font-semibold tracking-tight">AssessPro <span className="font-normal text-muted">exam</span></span>
        <span className="ml-auto text-sm text-muted">{aside}</span>
      </header>
      <main className={wide ? "mx-auto max-w-5xl px-6 py-10" : "mx-auto max-w-xl px-6 py-12"}>{children}</main>
    </div>
  );
}
