// "Read the demo guide first": the welcome screen keeps 'Start the demo' disabled until the guide was opened
// SINCE THE WELCOME SCREEN LAST APPEARED (a new page load, or the welcome coming back after "Restart demo").
// The guide opens in ANOTHER tab, so the flag lives in localStorage (shared by the tabs of the same origin) and
// the welcome screen hears about it through the 'storage' event (and re-reads it on focus).
// A page without storage still works (in memory, which then only covers this tab).
import { useEffect, useState } from "react";

const KEY = "senna.guideOpened";
const CHANGE = "senna:guide-opened";
let memory = false;

export function guideOpened(): boolean {
  if (memory) return true;
  try {
    return window.localStorage.getItem(KEY) === "1";
  } catch {
    return false;
  }
}

export function markGuideOpened(): void {
  memory = true;
  try {
    window.localStorage.setItem(KEY, "1");
  } catch {
    /* private window: the in-memory flag is enough for this tab */
  }
  window.dispatchEvent(new Event(CHANGE));
}

/** Forgets that the guide was read: the juror must open it again before the demo can start. */
export function resetGuideOpened(): void {
  memory = false;
  try {
    window.localStorage.removeItem(KEY);
  } catch {
    /* no storage: nothing else to clear */
  }
}

/**
 * True once the guide was opened (in any tab of this browser) since this component mounted.
 * Mounting clears the flag, so every page load and every return to the welcome screen asks for the guide again.
 */
export function useGuideOpened(): boolean {
  // Cleared in the initial state (not in an effect) so the first render is already locked; StrictMode's second
  // mount clears again before anything could have been read, which is harmless.
  const [opened, setOpened] = useState(() => {
    resetGuideOpened();
    return false;
  });
  useEffect(() => {
    const on = () => setOpened(guideOpened());
    window.addEventListener("storage", on);
    window.addEventListener(CHANGE, on);
    window.addEventListener("focus", on); // back from the guide tab: re-read, a missed event costs nothing
    on(); // a flag set between the first render and now
    return () => {
      window.removeEventListener("storage", on);
      window.removeEventListener(CHANGE, on);
      window.removeEventListener("focus", on);
    };
  }, []);
  return opened;
}
