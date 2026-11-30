// A number that counts to its new value instead of jumping: 85 -> 95 reads 86, 87, 88… in about half a second
// (ease-out, whole numbers only; the digits are tabular, see the .num class, so the pill never changes width).
// The first value shown appears at once (nothing to count from); a later change counts from what is on screen,
// also when a change arrives while the previous count is still running. prefers-reduced-motion: it just jumps.
import { useEffect, useRef, useState } from "react";
import { reducedMotion } from "./Flyer";

const COUNT_MS = 500;
const easeOut = (t: number) => 1 - (1 - t) ** 3;

export function useCountUp(value: number | null, ms: number = COUNT_MS): number | null {
  const [shown, setShown] = useState<number | null>(value);
  // What is on screen right now, as a fraction (the animation reads it when a new value interrupts it).
  const current = useRef<number | null>(value);
  useEffect(() => {
    if (value === null || current.current === null || reducedMotion() || value === current.current) {
      current.current = value;
      setShown(value);
      return;
    }
    const from = current.current;
    const start = performance.now();
    let raf = 0;
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / ms);
      current.current = from + (value - from) * easeOut(t);
      setShown(Math.round(current.current));
      if (t < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    // In a background tab the frames stop: still end on the right number.
    const done = window.setTimeout(() => {
      current.current = value;
      setShown(value);
    }, ms + 120);
    return () => {
      cancelAnimationFrame(raf);
      window.clearTimeout(done);
    };
  }, [value, ms]);
  return shown;
}

/** `<CountUp value={95} />` renders the counting number (no unit). */
export function CountUp({ value }: { value: number }) {
  return <>{useCountUp(value)}</>;
}
