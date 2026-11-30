// Side effects of the two alarms in the live cockpit: feeds the alarm engine from the state, unlocks
// the audio on the first gesture, blinks the tab title while the page is in the background, and shows
// "Click to enable sound" when an alarm is due but the browser still blocks audio.
import { useEffect, useReducer, useSyncExternalStore } from "react";
import { useCockpit } from "../bus";
import { onAlarmChange, refresh, setAlarmState, soundBlocked, wanted } from "../call/alarms";
import { onAudioState, unlockAudio } from "../call/radio";
import { SoundBar } from "../ui";

const TITLE: Record<"ring" | "siren", string> = {
  ring: "📞 Incoming call",
  siren: "⚠ DANGEROUS ORDER",
};

export function LiveAlerts() {
  const calls = useCockpit((s) => s.state.calls);
  const block = useCockpit((s) => s.state.block);
  const [, rerender] = useReducer((n: number) => n + 1, 0);

  const ringing = calls.filter((c) => c.direction === "inbound" && c.status === "ringing").map((c) => c.id);
  const ringingKey = ringing.join(",");
  const blockId = block?.status === "active" ? block.block_id : null;
  useEffect(() => {
    setAlarmState({ ringing: ringingKey === "" ? [] : ringingKey.split(","), block: blockId });
  }, [ringingKey, blockId]);

  // Browsers keep audio locked until a gesture, and may suspend it again (background tab, reload,
  // device change). Any click, key press or touch resumes it, as does coming back to the tab; the
  // loop that is due then starts as soon as the context runs. A 2 s check keeps the sound in line
  // with the state, whatever happened in between.
  useEffect(() => {
    const wake = () => {
      unlockAudio();
      refresh();
    };
    const onVisible = () => {
      if (!document.hidden) wake();
    };
    const events = ["pointerdown", "keydown", "touchstart"] as const;
    for (const e of events) window.addEventListener(e, wake, true);
    document.addEventListener("visibilitychange", onVisible);
    const offAudio = onAudioState(() => {
      refresh();
      rerender();
    });
    const offAlarm = onAlarmChange(rerender);
    const watchdog = setInterval(refresh, 2000);
    const stopAll = () => setAlarmState({ ringing: [], block: null });
    window.addEventListener("pagehide", stopAll);
    rerender(); // the state may have been fed before we were listening
    return () => {
      for (const e of events) window.removeEventListener(e, wake, true);
      document.removeEventListener("visibilitychange", onVisible);
      window.removeEventListener("pagehide", stopAll);
      clearInterval(watchdog);
      offAudio();
      offAlarm();
    };
  }, []);

  // Everything stops with the cockpit.
  useEffect(() => () => setAlarmState({ ringing: [], block: null }), []);

  const kind = wanted();
  useEffect(() => {
    if (kind === null) return;
    const base = document.title;
    let flip = false;
    const tick = () => {
      if (document.hidden) {
        flip = !flip;
        document.title = flip ? TITLE[kind] : base;
      } else {
        flip = false;
        document.title = base;
      }
    };
    tick();
    const timer = setInterval(tick, 1000);
    document.addEventListener("visibilitychange", tick);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", tick);
      document.title = base;
    };
  }, [kind]);

  return null;
}

/** True while something should sound but the audio is locked or suspended. */
function useSoundBlocked(): boolean {
  return useSyncExternalStore(
    (cb) => {
      const offA = onAlarmChange(cb);
      const offB = onAudioState(cb);
      return () => {
        offA();
        offB();
      };
    },
    soundBlocked,
  );
}

/** Persistent bar on top of the cockpit while a ring or the siren cannot be heard yet. */
export function SoundLockBar() {
  return useSoundBlocked() ? <SoundBar onClick={unlockAudio} /> : null;
}
