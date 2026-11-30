import { useState, type FormEvent, type ReactNode } from "react";
import { Icon } from "./icons";

export interface ComposerProps {
  placeholder?: string;
  value?: string;
  onChange?: (value: string) => void;
  onSubmit?: (value: string) => void;
  left?: ReactNode;
  disabled?: boolean;
}

export function Composer({ placeholder = "Ask Senna anything…", value, onChange, onSubmit, left, disabled = false }: ComposerProps) {
  const [inner, setInner] = useState("");
  const controlled = value !== undefined;
  const current = controlled ? value : inner;

  const set = (v: string) => {
    if (controlled) onChange?.(v);
    else setInner(v);
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (current.trim().length === 0) return;
    onSubmit?.(current);
    if (!controlled) setInner("");
  };

  return (
    <form className="composer" onSubmit={submit}>
      {left !== undefined && <span className="composer-left">{left}</span>}
      <input
        className="composer-input"
        placeholder={placeholder}
        value={current}
        disabled={disabled}
        onChange={(e) => set(e.target.value)}
      />
      <button type="submit" className="composer-send" aria-label="Send" disabled={disabled || current.trim().length === 0}>
        <Icon name="send" size={14} />
      </button>
    </form>
  );
}
