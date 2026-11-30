import { useState, type KeyboardEvent, type ReactNode } from "react";

export interface PermissionOption {
  label: string;
}

export interface PermissionPromptProps {
  /** Small muted line above the title, e.g. "SAEIV agent". */
  kicker?: string;
  title: string;
  /** Details of what is about to happen (fields, command...). */
  children?: ReactNode;
  question: string;
  /** Numbered choices. The last one is the refusal (Esc picks it). */
  options: PermissionOption[];
  onSelect?: (index: number) => void;
  /** Replaces the default keyboard hint (e.g. a countdown). */
  hint?: ReactNode;
  className?: string;
}

/** Approval box in the Claude Code style: a question and numbered choices, keyboard first. */
export function PermissionPrompt({ kicker, title, children, question, options, onSelect, hint, className }: PermissionPromptProps) {
  const [active, setActive] = useState(0);

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((i) => (i + 1) % options.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((i) => (i - 1 + options.length) % options.length);
    } else if (e.key === "Enter") {
      e.preventDefault();
      onSelect?.(active);
    } else if (e.key === "Escape") {
      e.preventDefault();
      onSelect?.(options.length - 1);
    } else if (/^[1-9]$/.test(e.key) && Number(e.key) <= options.length) {
      e.preventDefault();
      onSelect?.(Number(e.key) - 1);
    }
  };

  return (
    <div
      className={["permission", className].filter(Boolean).join(" ")}
      role="group"
      aria-label={title}
      tabIndex={0}
      onKeyDown={onKeyDown}
    >
      {kicker !== undefined && <div className="permission-kicker">{kicker}</div>}
      <div className="permission-title">{title}</div>
      {children !== undefined && <div className="permission-body">{children}</div>}
      <div className="permission-question">{question}</div>
      <div className="permission-options" role="listbox">
        {options.map((o, i) => (
          <button
            key={o.label}
            type="button"
            role="option"
            aria-selected={i === active}
            className={["permission-option", i === active ? "permission-option-active" : ""].filter(Boolean).join(" ")}
            onMouseEnter={() => setActive(i)}
            onClick={() => onSelect?.(i)}
          >
            <span className="permission-num">{i + 1}.</span>
            <span>{o.label}</span>
          </button>
        ))}
      </div>
      <div className="permission-hint">{hint ?? "Esc to cancel · ↑↓ to move · Enter to confirm"}</div>
    </div>
  );
}
