// Right-hand "Environment" column, on the width of Claude desktop's. Top to bottom: the validated procedure's
// checklist, the validated context, then the Agent tabs (one live card per tool, drawn here by LiveDock
// through a portal). Below 1100 px the whole column is a drawer, opened from the title bar.
import { useCallback, useEffect } from "react";
import { Icon } from "../ui";
import { EnvContext } from "./EnvContext";
import { EnvProcedure } from "./EnvProcedure";
import { EnvEmpty, EnvSection } from "./EnvSection";
import { setDrawer, useNarrow, usePanelUi } from "./panelUi";
import "./env.css";

export function EnvironmentPanel() {
  const count = usePanelUi((s) => s.count);
  const drawer = usePanelUi((s) => s.drawer);
  const narrow = useNarrow();
  const setHost = useCallback((el: HTMLElement | null) => usePanelUi.setState({ host: el }), []);

  // Wide again: the drawer state is forgotten. Esc closes the drawer.
  useEffect(() => {
    if (!narrow) setDrawer(false);
  }, [narrow]);
  useEffect(() => {
    if (!narrow || !drawer) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setDrawer(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [narrow, drawer]);

  const cls = ["envpanel", narrow ? "envpanel-drawer" : "", narrow && drawer ? "envpanel-open" : ""].filter(Boolean).join(" ");
  return (
    <>
      {narrow && drawer && <div className="envpanel-backdrop" onClick={() => setDrawer(false)} aria-hidden="true" />}
      <aside className={cls} aria-label="Environment" {...(narrow ? { inert: !drawer } : {})}>
        <header className="env-head">
          <span className="env-head-title">Environment</span>
          {narrow && (
            <button type="button" className="env-head-close" onClick={() => setDrawer(false)} aria-label="Close the environment panel">
              <Icon name="x" size={14} />
            </button>
          )}
        </header>
        <div className="env-scroll">
          <EnvProcedure />
          <EnvContext />
          {count === 0 && (
            <EnvSection title="Agent tabs">
              <EnvEmpty>The agents&apos; live screens will appear here</EnvEmpty>
            </EnvSection>
          )}
          <div className="envpanel-host" ref={setHost} />
        </div>
      </aside>
    </>
  );
}
