import type { BlockCleared } from "@contrat/types";

export interface BlockClearedMessageProps {
  cleared: BlockCleared;
  vehicle: string;
  time: string;
  /** Title of the new action that cancels the order. */
  actionTitle?: string;
  /** Scrolls to / opens that action. */
  onViewAction?: () => void;
  className?: string;
}

/** Green message once the dangerous tram is stopped. The order itself is still to cancel. */
export function BlockClearedMessage({ cleared, vehicle, time, actionTitle, onViewAction, className }: BlockClearedMessageProps) {
  return (
    <section className={["clearedmsg", className].filter(Boolean).join(" ")}>
      <div className="clearedmsg-head">
        <span className="clearedmsg-title">
          Tram {vehicle} stopped, the order still has to be cancelled formally
        </span>
        <span className="clearedmsg-time num">{time}</span>
      </div>
      <p className="clearedmsg-text">{cleared.resolution}</p>
      {onViewAction !== undefined && (
        <button type="button" className="clearedmsg-link" onClick={onViewAction}>
          {actionTitle ?? "Cancel the pass order"}
        </button>
      )}
    </section>
  );
}
