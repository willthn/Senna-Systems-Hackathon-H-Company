// Push-to-talk streaming to Gladia realtime. The back creates the session
// (POST /api/gladia/session, the API key stays there) and returns its WebSocket
// URL; the front streams 16 kHz PCM16 mono and reads partial/final transcripts.
// Any failure resolves to "no text": the caller then uses the scripted line.
import { BACK_URL } from "../bus";

const SAMPLE_RATE = 16000;

let micStream: MediaStream | null = null;

async function microphone(): Promise<MediaStream | null> {
  if (micStream && micStream.active) return micStream;
  try {
    micStream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
    });
    return micStream;
  } catch {
    return null;
  }
}

async function sessionUrl(): Promise<string | null> {
  try {
    const res = await fetch(`${BACK_URL}/api/gladia/session`, {
      method: "POST",
      signal: AbortSignal.timeout(3000),
    });
    if (!res.ok) return null;
    const body: unknown = await res.json().catch(() => null);
    if (typeof body === "string") return body;
    if (body && typeof body === "object") {
      const o = body as Record<string, unknown>;
      const url = o.url ?? o.session_url ?? o.websocket_url;
      if (typeof url === "string") return url;
    }
    return null;
  } catch {
    return null;
  }
}

export interface Transmission {
  /** Stop the mic; resolves with the best final text (empty when Gladia gave nothing). */
  stop(): Promise<string>;
}

/**
 * Open the mic and stream to Gladia. `onText` gets the running text (finals +
 * current partial). Never throws; without mic or Gladia it just yields "".
 */
export function transmit(onText: (text: string) => void): Transmission {
  let finals: string[] = [];
  let partial = "";
  let ws: WebSocket | null = null;
  let audio: AudioContext | null = null;
  let node: ScriptProcessorNode | null = null;
  let source: MediaStreamAudioSourceNode | null = null;
  let stopped = false;
  const queue: ArrayBuffer[] = [];
  let resolveFinal: (() => void) | null = null;

  const text = () => [...finals, partial].filter(Boolean).join(" ").trim();

  const start = async () => {
    const [stream, url] = await Promise.all([microphone(), sessionUrl()]);
    if (stopped || !stream || !url) return;

    try {
      ws = new WebSocket(url);
    } catch {
      return;
    }
    ws.binaryType = "arraybuffer";
    ws.onopen = () => {
      for (const chunk of queue.splice(0)) ws?.send(chunk);
    };
    ws.onmessage = (msg) => {
      if (typeof msg.data !== "string") return;
      let m: { type?: string; data?: { is_final?: boolean; utterance?: { text?: string } } };
      try {
        m = JSON.parse(msg.data);
      } catch {
        return;
      }
      if (m.type !== "transcript") return;
      const t = (m.data?.utterance?.text ?? "").trim();
      if (m.data?.is_final) {
        if (t) finals = [...finals, t];
        partial = "";
        resolveFinal?.();
      } else {
        partial = t;
      }
      onText(text());
    };
    ws.onerror = () => undefined;

    try {
      audio = new AudioContext({ sampleRate: SAMPLE_RATE });
      source = audio.createMediaStreamSource(stream);
      node = audio.createScriptProcessor(2048, 1, 1);
      node.onaudioprocess = (ev) => {
        const input = ev.inputBuffer.getChannelData(0);
        const pcm = new Int16Array(input.length);
        for (let i = 0; i < input.length; i += 1) {
          const s = Math.max(-1, Math.min(1, input[i]));
          pcm[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
        }
        if (ws && ws.readyState === WebSocket.OPEN) ws.send(pcm.buffer);
        else queue.push(pcm.buffer);
      };
      source.connect(node);
      node.connect(audio.destination);
    } catch {
      /* no audio capture: nothing streamed */
    }
  };

  const started = start();

  return {
    async stop() {
      stopped = true;
      await started;
      node?.disconnect();
      source?.disconnect();
      void audio?.close().catch(() => undefined);
      if (ws && ws.readyState === WebSocket.OPEN) {
        const waitFinal = new Promise<void>((resolve) => {
          resolveFinal = resolve;
          setTimeout(resolve, 900);
        });
        try {
          ws.send(JSON.stringify({ type: "stop_recording" }));
        } catch {
          /* socket closing */
        }
        if (partial) await waitFinal;
        ws.close();
      } else {
        ws?.close();
      }
      return text();
    },
  };
}
