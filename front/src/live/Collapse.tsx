// Smooth expand / collapse of a block's details: the height goes through grid-template-rows (0fr <-> 1fr), the
// content fades. The content stays mounted for the length of the closing transition, then unmounts. A block
// that is open at its first render does not animate in. prefers-reduced-motion: no transition (orchestra.css).
import { useEffect, useState, type ReactNode } from "react";

const MS = 240;

export function Collapse({ open, children, className = "", id }: { open: boolean; children: ReactNode; className?: string; id?: string }) {
  const [mounted, setMounted] = useState(open);
  const [shown, setShown] = useState(open);
  useEffect(() => {
    if (open) {
      setMounted(true);
      // one frame with the closed height, so the opening has something to transition from
      const raf = requestAnimationFrame(() => requestAnimationFrame(() => setShown(true)));
      return () => cancelAnimationFrame(raf);
    }
    setShown(false);
    const t = setTimeout(() => setMounted(false), MS + 20);
    return () => clearTimeout(t);
  }, [open]);
  if (!mounted) return null;
  return (
    <div className={`collapse${shown ? " collapse-open" : ""} ${className}`.trim()} id={id} aria-hidden={!open || undefined}>
      <div className="collapse-in">{children}</div>
    </div>
  );
}
