// "/guide": the demo guide (demo-guide.md next to this file) as a short, readable page. Public: it does not need the login.
// The Markdown carries the words; the one `:::shot` block in it becomes the annotated screenshot of the cockpit
// (the pictures and the marker positions are produced by `npm run guide-shot`, see front/tools/guide-shot.mjs).
import { Fragment, useEffect, useMemo } from "react";
import { navigate } from "../route";
import sennaLogo from "../live/senna-logo.svg";
import { markGuideOpened } from "./guideRead";
import { renderInline, renderMarkdown } from "./markdown";
import "./guide.css";

import cockpitUrl from "./assets/guide-cockpit.png";
import stopUrl from "./assets/guide-stop.png";
import shotMeta from "./assets/guide-shot.json";

// Bundled with the app (inside front/): the hosted build only copies front/, so a file under docs/ would be missing.
import guide from "./demo-guide.md?raw";

const GUIDE: string = guide;

interface Marker {
  n: number;
  x: number;
  y: number;
}
interface Picture {
  width: number;
  height: number;
  markers: Marker[];
}
const COCKPIT: Picture = shotMeta.cockpit;
const STOP: Picture = shotMeta.stop;

/** Splits the guide around its `:::shot` block: the text before, the legend lines inside, the text after. */
function splitShot(source: string): { before: string; legend: string[]; after: string } | null {
  const m = /^:::\s*shot\s*\n([\s\S]*?)^:::\s*$\n?/m.exec(source.replace(/\r\n?/g, "\n"));
  if (!m) return null;
  const text = source.replace(/\r\n?/g, "\n");
  return {
    before: text.slice(0, m.index),
    legend: m[1].split("\n").map((l) => l.trim()).filter(Boolean),
    after: text.slice(m.index + m[0].length),
  };
}

/** "3 · The actions Senna runs" -> { n: 3, text: "The actions Senna runs" } */
function parseLegend(lines: string[]): { n: number; text: string }[] {
  return lines.flatMap((l) => {
    const m = /^(\d+)\s*[·.:)\-–]\s*(.+)$/.exec(l);
    return m ? [{ n: Number(m[1]), text: m[2] }] : [];
  });
}

function Pin({ n }: { n: number }) {
  return <span className="guide-pin" aria-hidden="true">{n}</span>;
}

/** A screenshot with its numbered markers laid over it, in percent of the picture so they follow its size. */
function Annotated({ url, pic, alt }: { url: string; pic: Picture; alt: string }) {
  return (
    <div className="guide-shot-frame">
      <img className="guide-shot-img" src={url} width={pic.width} height={pic.height} alt={alt} />
      {pic.markers.map((m) => (
        <span key={m.n} className="guide-shot-pin" style={{ left: `${m.x}%`, top: `${m.y}%` }}>
          <Pin n={m.n} />
        </span>
      ))}
    </div>
  );
}

function Legend({ items, className }: { items: { n: number; text: string }[]; className?: string }) {
  return (
    <ul className={`guide-legend${className ? ` ${className}` : ""}`}>
      {items.map((it) => (
        <li key={it.n}>
          <Pin n={it.n} />
          <span>{renderInline(it.text, `lg${it.n}`)}</span>
        </li>
      ))}
    </ul>
  );
}

function Figure({ legend }: { legend: { n: number; text: string }[] }) {
  const main = legend.filter((l) => COCKPIT.markers.some((m) => m.n === l.n));
  const stop = legend.filter((l) => STOP.markers.some((m) => m.n === l.n));
  return (
    <figure className="guide-figure">
      <Annotated url={cockpitUrl} pic={COCKPIT} alt="The Senna cockpit during the demo, with numbered markers from 1 to 5 explained below" />
      <Legend items={main} />
      {stop.length > 0 && (
        <div className="guide-figure-stop">
          <div className="guide-figure-stop-img">
            <Annotated url={stopUrl} pic={STOP} alt="The red STOP alert, marker 6" />
          </div>
          <Legend items={stop} />
        </div>
      )}
    </figure>
  );
}

export function GuidePage() {
  const parts = useMemo(() => splitShot(GUIDE), []);
  const legend = useMemo(() => parseLegend(parts?.legend ?? []), [parts]);
  // Render each piece separately: the heading "What you will see" belongs to the text before the figure.
  const before = useMemo(() => renderMarkdown(parts ? parts.before : GUIDE), [parts]);
  const after = useMemo(() => (parts ? renderMarkdown(parts.after) : null), [parts]);
  useEffect(() => markGuideOpened(), []); // opening the guide, by the welcome link or by hand, unlocks the demo

  return (
    <div className="guide-page">
      <header className="guide-page-bar">
        <div className="guide-page-bar-in">
          <div className="guide-page-brand">
            <img className="guide-page-logo" src={sennaLogo} alt="Senna Systems" />
            <span className="guide-page-sep" aria-hidden="true" />
            <span className="guide-page-kind">Demo guide</span>
          </div>
          <a
            className="guide-page-back"
            href="/"
            onClick={(e) => {
              if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return;
              e.preventDefault();
              // The guide opens in its own tab: close it when the browser allows it, else go to the demo here.
              window.close();
              window.setTimeout(() => navigate("/"), 150);
            }}
          >
            <span aria-hidden="true">←</span> Back to the demo
          </a>
        </div>
      </header>
      <main className="guide-page-main">
        <article className="md">
          {before}
          {parts && (
            <Fragment>
              <Figure legend={legend} />
              {after}
            </Fragment>
          )}
        </article>
        <footer className="guide-page-foot">Senna Systems · Demo guide</footer>
      </main>
    </div>
  );
}
