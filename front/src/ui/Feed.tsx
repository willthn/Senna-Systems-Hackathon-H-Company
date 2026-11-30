import { useEffect, useRef, useState, type ReactNode } from "react";
import { Icon } from "./icons";

const STICK_THRESHOLD_PX = 24;

export interface FeedProps {
  title?: string;
  footer?: ReactNode;
  pinned?: ReactNode;
  children?: ReactNode;
  className?: string;
}

/**
 * Scrolling list that follows its newest line: it stays at the bottom while the content grows
 * (new turns, a turn typing itself in), unless the reader scrolled up. Then a small arrow brings
 * them back to the bottom.
 */
export function Feed({ title, footer, pinned, children, className }: FeedProps) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const contentRef = useRef<HTMLDivElement>(null);
  const stickToBottom = useRef(true);
  const [away, setAway] = useState(false);

  const toBottom = () => {
    const el = scrollRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  };

  // After every render, and whenever the content changes size on its own (a child component
  // re-rendering without this one), follow the bottom if we were there.
  useEffect(() => {
    if (stickToBottom.current) toBottom();
  });
  useEffect(() => {
    const content = contentRef.current;
    if (!content || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => {
      if (stickToBottom.current) toBottom();
    });
    observer.observe(content);
    return () => observer.disconnect();
  }, []);

  const onScroll = () => {
    const el = scrollRef.current;
    if (!el) return;
    const atBottom = el.scrollTop + el.clientHeight >= el.scrollHeight - STICK_THRESHOLD_PX;
    stickToBottom.current = atBottom;
    setAway(!atBottom);
  };

  return (
    <div className={["feed", className].filter(Boolean).join(" ")}>
      {title !== undefined && <div className="feed-title">{title}</div>}
      <div className="feed-viewport">
        <div className="feed-body" ref={scrollRef} onScroll={onScroll}>
          <div ref={contentRef}>{children}</div>
        </div>
        <div className="feed-fade" aria-hidden="true" />
        {away && (
          <button
            type="button"
            className="feed-jump"
            aria-label="Back to the latest"
            onClick={() => {
              stickToBottom.current = true;
              setAway(false);
              toBottom();
            }}
          >
            <Icon name="chevronDown" size={16} />
          </button>
        )}
      </div>
      {pinned !== undefined && <div className="feed-pinned">{pinned}</div>}
      {footer !== undefined && <div className="feed-footer">{footer}</div>}
    </div>
  );
}
