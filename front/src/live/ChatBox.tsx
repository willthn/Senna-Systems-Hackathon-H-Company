// The "Ask Senna" box at the bottom: one rounded line with + on the left and ↵ on the right.
// It grows upwards, line by line, when the text wraps or has line breaks (Shift+Enter).
// Enter sends.
import { useLayoutEffect, useRef, useState } from "react";
import { Icon } from "../ui";

const MAX_HEIGHT_PX = 200;

export interface ChatBoxProps {
  onSubmit: (text: string) => void;
  thinking?: boolean;
  placeholder?: string;
}

function ReturnIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M20 5v6a3 3 0 0 1-3 3H5" />
      <path d="M9 10l-4 4 4 4" />
    </svg>
  );
}

export function ChatBox({ onSubmit, thinking = false, placeholder = "Ask Senna…" }: ChatBoxProps) {
  const [text, setText] = useState("");
  const ref = useRef<HTMLTextAreaElement>(null);

  // Auto-height: shrink to one line, then grow to the content (capped, then it scrolls).
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, MAX_HEIGHT_PX)}px`;
  }, [text]);

  const send = () => {
    const q = text.trim();
    if (!q || thinking) return;
    onSubmit(q);
    setText("");
  };

  return (
    <form
      className="chatbox"
      onSubmit={(e) => {
        e.preventDefault();
        send();
      }}
      onClick={() => ref.current?.focus()}
    >
      <span className="chatbox-plus" aria-hidden="true">
        <Icon name="plus" size={16} />
      </span>
      <textarea
        ref={ref}
        className="chatbox-input"
        rows={1}
        value={text}
        placeholder={thinking ? "Senna is thinking…" : placeholder}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            send();
          }
        }}
      />
      <button type="submit" className="chatbox-send" aria-label="Send" disabled={thinking || text.trim().length === 0}>
        <ReturnIcon />
      </button>
    </form>
  );
}
