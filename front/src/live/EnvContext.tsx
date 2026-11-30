// "Context" block of the Environment column: what the regulator validated, as thin as it gets: one line, the
// procedure's title (regular weight) and a small pill with how sure Senna was.
import type { Procedure, Severity } from "@contrat/types";
import { useCockpit } from "../bus";
import { EnvEmpty, EnvSection } from "./EnvSection";
import { useCountUp } from "./useCountUp";

/** Senna's confidence as a percentage, from `Procedure.confidence` (0..1 or 0..100); null when the back sent none. */
export function confidencePercent(procedure: Procedure): number | null {
  const c = (procedure as Procedure & { confidence?: number | null }).confidence;
  if (typeof c !== "number" || !Number.isFinite(c)) return null;
  return Math.max(0, Math.min(100, Math.round(c <= 1 ? c * 100 : c)));
}

export function EnvContext() {
  const procedure = useCockpit((s) => s.state.procedure);
  if (!procedure || procedure.status !== "confirmed") return <EnvContextView />;
  return (
    <EnvContextView
      title={procedure.title}
      confidence={confidencePercent(procedure)}
    />
  );
}

export interface EnvContextViewProps {
  /** Without a title (nothing validated yet) the placeholder shows. */
  title?: string;
  /** 0..100, or null when the back sent none. */
  confidence?: number | null;
  /** No longer shown (kept so older callers keep compiling). */
  severity?: Severity | null;
  /** No longer shown (the block is thin); still accepted so older callers keep compiling. */
  answers?: { question: string; answer: string }[];
}

/** The block itself, without the store (the gallery shows it with made-up values). */
export function EnvContextView({ title, confidence = null }: EnvContextViewProps) {
  const shown = useCountUp(confidence);
  return (
    <EnvSection title="Context" slot="context">
      {title === undefined ? (
        <EnvEmpty>The validated context will appear here</EnvEmpty>
      ) : (
        <div className="envctx">
          <span className="envctx-title">{title}</span>
          {confidence !== null && (
            <span className="envctx-pill num" title="How sure Senna is that this is the right procedure">
              {shown}%
            </span>
          )}
        </div>
      )}
    </EnvSection>
  );
}
