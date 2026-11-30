// "Other procedure ▾" dropdown of the suggestion popup: the alternatives, each with its score.
import { useEffect, useRef, useState } from "react";
import type { Procedure } from "@contrat/types";
import { Icon } from "../ui";
import { alternativeProcedures, type ProcedureOption } from "./procedureOptions";

export interface ProcedureMenuProps {
  procedure: Procedure;
  onChoose: (option: ProcedureOption) => void;
  disabled?: boolean;
}

export function ProcedureMenu({ procedure, onChoose, disabled = false }: ProcedureMenuProps) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const options = alternativeProcedures(procedure);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("mousedown", onDown);
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("mousedown", onDown);
      window.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div className="pmenu" ref={ref}>
      <button
        type="button"
        className="pmenu-btn"
        aria-haspopup="listbox"
        aria-expanded={open}
        disabled={disabled}
        onClick={(e) => {
          e.currentTarget.blur(); // the space bar belongs to the call, not to this button
          setOpen((o) => !o);
        }}
      >
        Other procedure <Icon name="chevronDown" size={14} />
      </button>
      {open && (
        <ul className="pmenu-list" role="listbox">
          {options.map((o) => (
            <li key={o.procedure_id}>
              <button
                type="button"
                role="option"
                aria-selected={false}
                className="pmenu-option"
                onClick={(e) => {
                  e.currentTarget.blur();
                  setOpen(false);
                  onChoose(o);
                }}
              >
                <span className="pmenu-title">{o.title}</span>
                {o.confidence !== undefined && <span className="pmenu-score num">{Math.round(o.confidence)}%</span>}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
