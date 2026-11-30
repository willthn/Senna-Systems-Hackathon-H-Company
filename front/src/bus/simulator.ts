import scenarioRaw from "@contrat/scenario_demo.jsonl?raw";
import type { Event as SennaEvent, Ts } from "@contrat/types";
import { useBusStatus, useCockpit, type SimState } from "./store";

const events: SennaEvent[] = scenarioRaw
  .split("\n")
  .map((line) => line.trim())
  .filter((line) => line.length > 0)
  .flatMap((line) => {
    try {
      return [JSON.parse(line) as SennaEvent];
    } catch (err) {
      console.warn("[sim] skipping invalid scenario line:", line, err);
      return [];
    }
  });

const total = events.length;

function tsSeconds(ts: Ts): number {
  const [h = 0, m = 0, s = 0] = ts.split(":").map(Number);
  return h * 3600 + m * 60 + s;
}

let index = 0;
let playing = false;
let speed: 1 | 2 | 4 = 1;
let timer: ReturnType<typeof setTimeout> | null = null;

function currentSim(): SimState {
  return {
    status: playing ? "playing" : index >= total ? "ended" : "paused",
    index,
    total,
    speed,
    nextTs: index < total ? events[index].ts : null,
  };
}

function pushSim() {
  useBusStatus.setState({ sim: currentSim() });
}

function clearTimer() {
  if (timer !== null) {
    clearTimeout(timer);
    timer = null;
  }
}

function schedule() {
  clearTimer();
  if (!playing) {
    pushSim();
    return;
  }
  if (index >= total) {
    playing = false;
    pushSim();
    return;
  }
  const prevTs = index > 0 ? events[index - 1].ts : events[index].ts;
  const delay = Math.max(
    0,
    ((tsSeconds(events[index].ts) - tsSeconds(prevTs)) * 1000) / speed,
  );
  pushSim();
  timer = setTimeout(dispatchNext, delay);
}

function dispatchNext() {
  timer = null;
  if (index >= total) {
    playing = false;
    pushSim();
    return;
  }
  useCockpit.getState().dispatch(events[index]);
  index += 1;
  schedule();
}

export function play() {
  if (index >= total) reset();
  playing = true;
  schedule();
}

export function pause() {
  playing = false;
  clearTimer();
  pushSim();
}

export function next() {
  clearTimer();
  if (index < total) {
    useCockpit.getState().dispatch(events[index]);
    index += 1;
  }
  schedule();
}

export function setSpeed(s: 1 | 2 | 4) {
  speed = s;
  if (playing) schedule();
  else pushSim();
}

export function reset() {
  clearTimer();
  playing = false;
  useCockpit.getState().reset();
  if (total > 0) {
    useCockpit.getState().dispatch(events[0]);
    index = 1;
  } else {
    index = 0;
  }
  pushSim();
}

export function startSimulator(): void {
  const params = new URLSearchParams(window.location.search);

  const speedParam = params.get("speed");
  if (speedParam === "1" || speedParam === "2" || speedParam === "4") {
    speed = Number(speedParam) as 1 | 2 | 4;
  }

  const seekParam = params.get("seek");
  const seek = seekParam === null ? 0 : Math.max(0, Math.min(total, Number.parseInt(seekParam, 10) || 0));
  const count = Math.max(1, Math.min(total, seek));
  for (let i = 0; i < count; i += 1) {
    useCockpit.getState().dispatch(events[i]);
  }
  index = count;

  if (params.get("autoplay") === "1") {
    playing = true;
  }
  schedule();
}
