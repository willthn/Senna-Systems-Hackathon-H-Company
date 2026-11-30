export type TramLine = "T1" | "T2";

export interface LineBadgeProps {
  line: TramLine;
}

export function LineBadge({ line }: LineBadgeProps) {
  return <span className={`linebadge linebadge-${line.toLowerCase()}`}>{line}</span>;
}
