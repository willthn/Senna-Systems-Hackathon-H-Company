import type { ButtonHTMLAttributes, ReactNode } from "react";

export type IconButtonTone = "call" | "danger" | "ink" | "neutral";
export type IconButtonSize = "sm" | "md" | "lg";

export interface IconButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  tone?: IconButtonTone;
  size?: IconButtonSize;
  icon: ReactNode;
  label: string;
  pulse?: boolean;
}

export function IconButton({
  tone = "neutral",
  size = "md",
  icon,
  label,
  pulse = false,
  className,
  type = "button",
  ...rest
}: IconButtonProps) {
  return (
    <button
      type={type}
      className={["iconbtn", `iconbtn-${tone}`, `iconbtn-${size}`, pulse ? "iconbtn-pulse" : "", className]
        .filter(Boolean)
        .join(" ")}
      aria-label={label}
      title={label}
      {...rest}
    >
      {icon}
    </button>
  );
}
