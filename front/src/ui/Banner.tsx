import type { ReactNode } from "react";

export interface BannerProps {
  tone: "danger" | "ok";
  title: string;
  children?: ReactNode;
  meta?: ReactNode;
  action?: ReactNode;
}

export function Banner({ tone, title, children, meta, action }: BannerProps) {
  const bodyTitle = typeof children === "string" ? children : undefined;
  return (
    <div className={`banner banner-${tone}`} role="alert">
      <div className="banner-main">
        <div className="banner-line">
          <span className="banner-title">{title}</span>
          {children !== undefined && (
            <span className="banner-body" title={bodyTitle}>
              {children}
            </span>
          )}
        </div>
        {meta !== undefined && <div className="banner-meta">{meta}</div>}
      </div>
      {action !== undefined && <div className="banner-action">{action}</div>}
    </div>
  );
}
