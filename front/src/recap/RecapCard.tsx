import type { Recap } from "@contrat/types";
import { BACK_URL } from "../bus";
import { Button, Icon } from "../ui";
import "./recap.css";

function formatDurationLong(totalSeconds: number): string {
  const s = Math.max(0, Math.round(totalSeconds));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return r === 0 ? `${m} min` : `${m} min ${r} s`;
}

function formatMoney(amount: number, currency: string | null | undefined): string {
  try {
    return new Intl.NumberFormat("en-GB", {
      style: "currency",
      currency: (currency ?? "eur").toUpperCase(),
    }).format(amount);
  } catch {
    return `${amount.toFixed(2)} ${currency ?? ""}`.trim();
  }
}

function absolute(url: string): string {
  try {
    return new URL(url, BACK_URL).toString();
  } catch {
    return url;
  }
}

export interface RecapCardProps {
  recap: Recap;
}

/** End-of-incident summary, shown at the top of the actions column. */
export function RecapCard({ recap }: RecapCardProps) {
  const verified = recap.actions.filter((a) => a.verified === true).length;
  const fallback = recap.actions.filter((a) => a.mode === "fallback").length;
  const billing = recap.billing;
  const billingOk = billing.status === "ok";

  return (
    <div className="recap">
      <div className="recap-head">
        <span className="recap-check">
          <Icon name="check" size={14} />
        </span>
        <span className="recap-title">Incident closed</span>
        <span className="recap-id">{recap.incident_id}</span>
      </div>

      <div className="recap-stats">
        <div className="recap-stat">
          <div className="recap-stat-value">{formatDurationLong(recap.duration_s)}</div>
          <div className="recap-stat-label">Total duration</div>
        </div>
        <div className="recap-stat">
          <div className="recap-stat-value">
            {verified}
            <span className="recap-stat-of"> of {recap.actions.length}</span>
          </div>
          <div className="recap-stat-label">Actions verified</div>
        </div>
        <div className="recap-stat">
          <div className="recap-stat-value">{fallback}</div>
          <div className="recap-stat-label">Fallbacks</div>
        </div>
      </div>

      <ol className="recap-tl">
        {recap.timeline.map((t, i) => (
          <li key={i} className="recap-tl-item">
            <span className="recap-tl-ts">{t.ts.slice(0, 5)}</span>
            <span className="recap-tl-dot" />
            <span className="recap-tl-label">{t.label}</span>
          </li>
        ))}
      </ol>

      {billingOk && (
        <div className="recap-billing">
          <span className="recap-billing-name">Billing</span>
          <span className="recap-billing-value">
            {billing.customer ?? "Customer"}
            {billing.monthly_quantity != null && ` · ${billing.monthly_quantity} incident${billing.monthly_quantity === 1 ? "" : "s"} this month`}
            {billing.estimated_amount != null && ` · ${formatMoney(billing.estimated_amount, billing.currency)} est.`}
          </span>
          {billing.dashboard_url && (
            <a className="recap-link" href={billing.dashboard_url} target="_blank" rel="noreferrer">
              Stripe
            </a>
          )}
        </div>
      )}

      {recap.report_url && (
        <div className="recap-footer">
          <Button
            variant="primary"
            size="sm"
            icon={<Icon name="externalLink" size={13} />}
            onClick={() => window.open(absolute(recap.report_url ?? ""), "_blank", "noopener")}
          >
            Open incident report
          </Button>
        </div>
      )}
    </div>
  );
}
