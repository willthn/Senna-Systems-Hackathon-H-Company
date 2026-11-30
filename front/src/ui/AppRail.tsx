import { useState } from "react";
import { Icon } from "./icons";
import { SennaLogo } from "./SennaLogo";

export interface ChatHistoryItem {
  id: string;
  title: string;
  meta?: string;
  active?: boolean;
}

export interface AppRailProps {
  history?: ChatHistoryItem[];
  defaultHistoryOpen?: boolean;
  onNewChat?: () => void;
  onSelectChat?: (id: string) => void;
  onSettings?: () => void;
  settingsActive?: boolean;
  className?: string;
}

/** Light vertical menu: Senna logo, new chat, chat history flyout. */
export function AppRail({
  history = [],
  defaultHistoryOpen = false,
  onNewChat,
  onSelectChat,
  onSettings,
  settingsActive = false,
  className,
}: AppRailProps) {
  const [open, setOpen] = useState(defaultHistoryOpen);

  return (
    <nav className={["apprail", className].filter(Boolean).join(" ")} aria-label="Senna">
      <span className="apprail-logo">
        <SennaLogo size={30} />
      </span>
      <button
        type="button"
        className="apprail-btn apprail-btn-new"
        aria-label="New chat"
        title="New chat"
        onClick={onNewChat}
      >
        <Icon name="plus" size={18} />
      </button>
      <button
        type="button"
        className={["apprail-btn", open ? "apprail-btn-active" : ""].filter(Boolean).join(" ")}
        aria-label="Chat history"
        aria-expanded={open}
        title="Chat history"
        onClick={() => setOpen((o) => !o)}
      >
        <Icon name="clock" size={18} />
      </button>

      {onSettings !== undefined && (
        <button
          type="button"
          className={["apprail-btn", "apprail-btn-bottom", settingsActive ? "apprail-btn-active" : ""].filter(Boolean).join(" ")}
          aria-label="Settings"
          aria-current={settingsActive ? "page" : undefined}
          title="Settings"
          onClick={onSettings}
        >
          <Icon name="settings" size={18} />
        </button>
      )}

      {open && (
        <div className="apprail-flyout" role="menu">
          <div className="apprail-flyout-title">Chat history</div>
          {history.length === 0 && <div className="apprail-flyout-empty">No previous chats</div>}
          {history.map((item) => (
            <button
              key={item.id}
              type="button"
              role="menuitem"
              className={["apprail-chat", item.active ? "apprail-chat-active" : ""].filter(Boolean).join(" ")}
              onClick={() => onSelectChat?.(item.id)}
            >
              <span className="apprail-chat-title">{item.title}</span>
              {item.meta !== undefined && <span className="apprail-chat-meta">{item.meta}</span>}
            </button>
          ))}
        </div>
      )}
    </nav>
  );
}
