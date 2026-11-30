// A minimal Markdown renderer, no dependency: headings, paragraphs, bold / italic, lists (one nesting level
// per two spaces), links, inline and fenced code, quotes, rules and one simple pipe table.
// Guide extras, all plain text in the .md file:
//   [[Space]]                  a keyboard key
//   ## Step 2 · Title          a numbered step card (it holds everything up to the next ## heading)
//   :::see / :::do / :::say    "What you will see" / "What you do" / "What you say" blocks
//   :::tip / :::warn           callout boxes
//   :::big                     the one call-to-action block, large and dark (GuidePage)
//   :::flow                    the steps at a glance (one line = one chip)
//   ::: closes a block
// It builds React elements (never raw HTML), so a guide can not inject markup.
import type { ReactNode } from "react";

const SAFE_URL = /^(https?:\/\/|mailto:|\/|#)/i;

/** Inline: `code`, **bold**, *italic* / _italic_, [text](url). */
export function renderInline(text: string, keyPrefix = "i"): ReactNode[] {
  const out: ReactNode[] = [];
  const re = /`([^`]+)`|\*\*([^*]+)\*\*|(?<![\w*])\*([^*\s][^*]*)\*(?![\w*])|(?<![\w_])_([^_\s][^_]*)_(?![\w_])|\[\[([^\]]+)\]\]|\[([^\]]+)\]\(([^)\s]+)\)/g;
  let last = 0;
  let n = 0;
  for (let m = re.exec(text); m !== null; m = re.exec(text)) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const key = `${keyPrefix}-${n++}`;
    if (m[1] !== undefined) out.push(<code key={key}>{m[1]}</code>);
    else if (m[2] !== undefined) out.push(<strong key={key}>{renderInline(m[2], key)}</strong>);
    else if (m[3] !== undefined || m[4] !== undefined) out.push(<em key={key}>{renderInline((m[3] ?? m[4]) as string, key)}</em>);
    else if (m[5] !== undefined) out.push(<kbd key={key} className="md-key">{m[5]}</kbd>);
    else if (m[6] !== undefined && m[7] !== undefined) {
      const external = /^https?:/i.test(m[7]);
      out.push(
        SAFE_URL.test(m[7]) ? (
          <a key={key} href={m[7]} {...(external ? { target: "_blank", rel: "noopener noreferrer" } : {})}>
            {renderInline(m[6], key)}
          </a>
        ) : (
          <span key={key}>{m[6]}</span>
        ),
      );
    }
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

const BULLET = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/;
const isTableSep = (l: string) => /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(l) && l.includes("-");
const splitRow = (l: string) => l.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());

interface ListItem {
  text: string;
  children: ListItem[];
}

/** Builds the nested items of a list from consecutive bullet lines. */
function collectList(lines: string[], start: number): { ordered: boolean; items: ListItem[]; next: number } {
  const first = BULLET.exec(lines[start]) as RegExpExecArray;
  const ordered = /\d/.test(first[2]);
  const root: ListItem[] = [];
  const stack: { indent: number; items: ListItem[] }[] = [{ indent: first[1].length, items: root }];
  let i = start;
  for (; i < lines.length; i += 1) {
    const m = BULLET.exec(lines[i]);
    if (m) {
      const indent = m[1].replace(/\t/g, "  ").length;
      while (stack.length > 1 && indent < stack[stack.length - 1].indent) stack.pop();
      const top = stack[stack.length - 1];
      if (indent > top.indent && top.items.length > 0) {
        const parent = top.items[top.items.length - 1];
        stack.push({ indent, items: parent.children });
      }
      const item: ListItem = { text: m[3], children: [] };
      stack[stack.length - 1].items.push(item);
    } else if (/^\s+\S/.test(lines[i]) && root.length > 0) {
      // A continuation line of the last item.
      let target = root;
      while (target[target.length - 1].children.length > 0) target = target[target.length - 1].children;
      target[target.length - 1].text += ` ${lines[i].trim()}`;
    } else break;
  }
  return { ordered, items: root, next: i };
}

function renderItems(items: ListItem[], ordered: boolean, key: string): ReactNode {
  const Tag = ordered ? "ol" : "ul";
  return (
    <Tag key={key}>
      {items.map((it, i) => (
        <li key={i}>
          {renderInline(it.text, `${key}-${i}`)}
          {it.children.length > 0 && renderItems(it.children, ordered, `${key}-${i}-c`)}
        </li>
      ))}
    </Tag>
  );
}

const BLOCK_LABEL: Record<string, string> = { see: "What you will see", do: "What you do", say: "What you say" };
const CALLOUT: Record<string, string> = { tip: "Tip", warn: "Careful" };
const STEP_HEADING = /^Step\s+(\d+)\s*[·:.\-–]\s*(.+)$/;

/** A `:::kind` block: the body is Markdown, except `flow` (chips) and `say` (one speech bubble per line). */
function renderDirective(kind: string, body: string[], key: string): ReactNode | null {
  if (kind === "flow") {
    const items = body.map((l) => l.trim().replace(/^[-*]\s+/, "")).filter(Boolean);
    return (
      <ol className="md-flow" key={key}>
        {items.map((t, j) => (
          <li key={j}>
            <span className="md-flow-n" aria-hidden="true">{j + 1}</span>
            <span>{renderInline(t, `${key}-${j}`)}</span>
          </li>
        ))}
      </ol>
    );
  }
  if (kind === "say") {
    return (
      <div className="md-block md-say" key={key}>
        <div className="md-block-label">{BLOCK_LABEL.say}</div>
        {body.map((l) => l.trim()).filter(Boolean).map((t, j) => <p className="md-bubble" key={j}>{renderInline(t, `${key}-${j}`)}</p>)}
      </div>
    );
  }
  if (BLOCK_LABEL[kind]) {
    return (
      <div className={`md-block md-${kind}`} key={key}>
        <div className="md-block-label">{BLOCK_LABEL[kind]}</div>
        {renderMarkdown(body.join("\n"))}
      </div>
    );
  }
  if (kind === "big") {
    const lines = body.map((l) => l.trim()).filter(Boolean);
    return (
      <aside className="md-big" key={key} role="note">
        {lines.map((t, j) => <p key={j} className={j === 0 ? "md-big-lead" : "md-big-text"}>{renderInline(t, `${key}-${j}`)}</p>)}
      </aside>
    );
  }
  if (CALLOUT[kind]) {
    return (
      <aside className={`md-callout md-callout-${kind}`} key={key} role="note">
        <div className="md-callout-label">{CALLOUT[kind]}</div>
        {renderMarkdown(body.join("\n"))}
      </aside>
    );
  }
  return null;
}

export function renderMarkdown(source: string): ReactNode[] {
  const lines = source.replace(/\r\n?/g, "\n").split("\n");
  const out: ReactNode[] = [];
  let group: ReactNode[] | null = null; // the open step card
  let groupKey = "";
  const flush = () => {
    if (group) out.push(<section className="md-stepcard" key={groupKey}>{group}</section>);
    group = null;
  };
  const push = (node: ReactNode) => (group ? group.push(node) : out.push(node));
  let i = 0;
  let k = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (line.trim() === "") {
      i += 1;
      continue;
    }
    const key = `b${k++}`;

    const dir = /^:::\s*(\w+)\s*$/.exec(line);
    if (dir) {
      const body: string[] = [];
      i += 1;
      while (i < lines.length && !/^:::\s*$/.test(lines[i])) body.push(lines[i++]);
      i += 1;
      const node = renderDirective(dir[1], body, key);
      if (node) push(node);
      continue;
    }

    const fence = /^\s*(```|~~~)/.exec(line);
    if (fence) {
      const body: string[] = [];
      i += 1;
      while (i < lines.length && !lines[i].trim().startsWith(fence[1])) body.push(lines[i++]);
      i += 1;
      push(<pre key={key}><code>{body.join("\n")}</code></pre>);
      continue;
    }

    const h = /^(#{1,4})\s+(.*?)\s*#*\s*$/.exec(line);
    if (h) {
      const level = h[1].length;
      const Tag = `h${level}` as "h1" | "h2" | "h3" | "h4";
      if (level <= 2) flush(); // a new section closes the open step card
      const step = level === 2 ? STEP_HEADING.exec(h[2]) : null;
      if (step) {
        group = [
          <h2 className="md-step-title" key={`${key}-h`}>
            <span className="md-step-n" aria-hidden="true">{step[1]}</span>
            <span>{renderInline(step[2], key)}</span>
          </h2>,
        ];
        groupKey = key;
      } else out.push(<Tag key={key}>{renderInline(h[2], key)}</Tag>);
      i += 1;
      continue;
    }

    if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) {
      push(<hr key={key} />);
      i += 1;
      continue;
    }

    if (line.includes("|") && i + 1 < lines.length && isTableSep(lines[i + 1])) {
      const head = splitRow(line);
      const rows: string[][] = [];
      i += 2;
      while (i < lines.length && lines[i].includes("|") && lines[i].trim() !== "") rows.push(splitRow(lines[i++]));
      push(
        <div className="md-table" key={key}>
          <table>
            <thead>
              <tr>{head.map((c, j) => <th key={j}>{renderInline(c, `${key}-h${j}`)}</th>)}</tr>
            </thead>
            <tbody>
              {rows.map((r, j) => (
                <tr key={j}>{head.map((_, c) => <td key={c}>{renderInline(r[c] ?? "", `${key}-${j}-${c}`)}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      continue;
    }

    if (/^\s*>/.test(line)) {
      const body: string[] = [];
      while (i < lines.length && /^\s*>/.test(lines[i])) body.push(lines[i++].replace(/^\s*>\s?/, ""));
      push(<blockquote key={key}>{renderMarkdown(body.join("\n"))}</blockquote>);
      continue;
    }

    if (BULLET.test(line)) {
      const list = collectList(lines, i);
      push(renderItems(list.items, list.ordered, key));
      i = list.next;
      continue;
    }

    // Paragraph: until a blank line or the start of another block.
    const para: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() !== "" &&
      !/^\s*(```|~~~|#{1,4}\s|>|:::)/.test(lines[i]) &&
      !BULLET.test(lines[i]) &&
      !(lines[i].includes("|") && i + 1 < lines.length && isTableSep(lines[i + 1]))
    ) {
      para.push(lines[i++].trim());
    }
    push(<p key={key}>{renderInline(para.join(" "), key)}</p>);
  }
  flush();
  return out;
}
