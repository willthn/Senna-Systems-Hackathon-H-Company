// State shared by the Environment column (EnvironmentPanel), the agent tabs inside it (LiveDock) and the
// toggle in the title bar.
import { useEffect, useState } from "react";
import { create } from "zustand";

/** Below this width the Environment column slides over the page as a drawer instead of pushing it. */
export const NARROW_QUERY = "(max-width: 1099px)";

interface PanelUi {
  /** The Agent tabs section is expanded (its cards are shown). */
  open: boolean;
  /** Number of agent cards (one per tool): the N of "Agent tabs · N". */
  count: number;
  /** The Environment column's slot where the agent cards are drawn. */
  host: HTMLElement | null;
  /** Expands or collapses the Agent tabs section. */
  toggle: (() => void) | null;
  /** Narrow screens: the Environment drawer is open. */
  drawer: boolean;
}

export const usePanelUi = create<PanelUi>()(() => ({ open: false, count: 0, host: null, toggle: null, drawer: false }));

export const setDrawer = (drawer: boolean) => usePanelUi.setState({ drawer });

export function useNarrow(): boolean {
  const [narrow, setNarrow] = useState(() => window.matchMedia(NARROW_QUERY).matches);
  useEffect(() => {
    const mq = window.matchMedia(NARROW_QUERY);
    const on = () => setNarrow(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return narrow;
}
