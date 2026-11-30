export interface KeyValueProps {
  fields: Record<string, string>;
  className?: string;
}

export function KeyValue({ fields, className }: KeyValueProps) {
  const entries = Object.entries(fields);
  if (entries.length === 0) return null;
  return (
    <dl className={["keyvalue", className].filter(Boolean).join(" ")}>
      {entries.map(([k, v]) => (
        <div key={k} className="kv-row">
          <dt className="kv-key">{k}</dt>
          <dd className="kv-val">{v}</dd>
        </div>
      ))}
    </dl>
  );
}
