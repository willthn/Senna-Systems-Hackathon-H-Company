import type { ReactNode } from "react";

export type MessageRole = "senna" | "controller";

export interface MessageProps {
  role: MessageRole;
  time?: string;
  children?: ReactNode;
}

export function Message({ role, time, children }: MessageProps) {
  if (role === "controller") {
    return (
      <div className="message message-controller">
        {time !== undefined && <div className="message-time message-time-right">{time}</div>}
        <div className="message-bubble">{children}</div>
      </div>
    );
  }
  return (
    <div className="message message-senna">
      <div className="message-meta">
        <span className="message-author">Senna</span>
        {time !== undefined && <span className="message-time">{time}</span>}
      </div>
      <div className="message-text">{children}</div>
    </div>
  );
}
