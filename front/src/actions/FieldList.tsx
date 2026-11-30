import { KeyValue } from "../ui";

const LONG_VALUE = 48;

export interface FieldListProps {
  fields: Record<string, string>;
  /** Max short key/value rows shown (long text fields always show). */
  maxRows?: number;
  onMore?: () => void;
}

/**
 * Legacy fields: short values as key/value rows, long free text (passenger message,
 * main courante 'Intitulé') as a quoted block so it reads in full.
 */
export function FieldList({ fields, maxRows, onMore }: FieldListProps) {
  const entries = Object.entries(fields);
  const long = entries.filter(([, v]) => v.length > LONG_VALUE);
  const short = entries.filter(([, v]) => v.length <= LONG_VALUE);
  // Show every row when they fit; otherwise keep a short preview and a "+N more" link.
  const shown = maxRows === undefined || short.length <= maxRows ? short : short.slice(0, maxRows - 1);
  const hidden = short.length - shown.length;

  return (
    <div className="a4-fields">
      {long.map(([k, v]) => (
        <div key={k} className="a4-longfield">
          <div className="kv-key">{k}</div>
          <div className="a4-longfield-text">{v}</div>
        </div>
      ))}
      <KeyValue fields={Object.fromEntries(shown)} />
      {hidden > 0 && (
        <button type="button" className="a4-more" onClick={onMore} disabled={onMore === undefined}>
          +{hidden} more {hidden === 1 ? "field" : "fields"}
        </button>
      )}
    </div>
  );
}
