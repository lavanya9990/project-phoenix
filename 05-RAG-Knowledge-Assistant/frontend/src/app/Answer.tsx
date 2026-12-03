import { Fragment, ReactNode } from "react";

/** Small, safe Markdown renderer: code fences, lists, tables, headings, **bold**, `code` and [n] citations.
 *  It builds React elements only (no innerHTML), so model output can never inject HTML. */

type Props = {
  text: string;
  citationNumbers: number[];
  onCite: (n: number) => void;
};

const INLINE = /(\*\*[^*]+\*\*|`[^`]+`|\[\d+\])/g;

function inline(text: string, props: Props): ReactNode[] {
  return text.split(INLINE).map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return <strong key={i}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return <code key={i}>{part.slice(1, -1)}</code>;
    }
    const cite = /^\[(\d+)\]$/.exec(part);
    if (cite && props.citationNumbers.includes(Number(cite[1]))) {
      const n = Number(cite[1]);
      return (
        <button key={i} className="cite" onClick={() => props.onCite(n)} title={`Show source ${n}`}>
          {n}
        </button>
      );
    }
    return <Fragment key={i}>{part}</Fragment>;
  });
}

const LIST_ITEM = /^\s*([-*]|\d+\.)\s+/;
const HEADING = /^#{1,4}\s+(.*)$/;

type Kind = "list" | "table" | "text";

function kindOf(line: string): Kind {
  if (LIST_ITEM.test(line)) return "list";
  if (line.trim().startsWith("|")) return "table";
  return "text";
}

function cells(line: string): string[] {
  return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((cell) => cell.trim());
}

function table(lines: string[], key: string, props: Props): ReactNode {
  const rows = lines.filter((line) => !/^\s*\|?[\s:|-]+\|?\s*$/.test(line)).map(cells);
  const head = rows[0];
  // Text after the last pipe (often a citation like [1]) joins the row's last cell.
  const body = rows
    .slice(1)
    .map((row) => (row.length > head.length ? [...row.slice(0, head.length - 1), row.slice(head.length - 1).join(" ")] : row));
  return (
    <table key={key}>
      <thead>
        <tr>
          {head.map((cell, i) => (
            <th key={i}>{inline(cell, props)}</th>
          ))}
        </tr>
      </thead>
      <tbody>
        {body.map((row, r) => (
          <tr key={r}>
            {row.map((cell, i) => (
              <td key={i}>{inline(cell, props)}</td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Render one blank-line-separated block, grouping runs of list or table lines. */
function textBlock(block: string, key: string, props: Props): ReactNode[] {
  const runs: { kind: Kind; lines: string[] }[] = [];
  for (const line of block.split("\n")) {
    const kind = kindOf(line);
    const last = runs[runs.length - 1];
    if (last && last.kind === kind) last.lines.push(line);
    else runs.push({ kind, lines: [line] });
  }
  return runs.map((run, r) => {
    const id = `${key}-${r}`;
    if (run.kind === "table") return table(run.lines, id, props);
    if (run.kind === "list") {
      const items = run.lines.map((line, i) => <li key={i}>{inline(line.replace(LIST_ITEM, ""), props)}</li>);
      return /^\s*\d+\./.test(run.lines[0]) ? <ol key={id}>{items}</ol> : <ul key={id}>{items}</ul>;
    }
    const heading = run.lines.length === 1 ? HEADING.exec(run.lines[0]) : null;
    if (heading) return <h4 key={id}>{inline(heading[1], props)}</h4>;
    return (
      <p key={id}>
        {run.lines.map((line, i) => (
          <Fragment key={i}>
            {i > 0 && <br />}
            {inline(line, props)}
          </Fragment>
        ))}
      </p>
    );
  });
}

export default function Answer(props: Props) {
  const parts = props.text.split(/```[\w+-]*\n?([\s\S]*?)```/g);
  return (
    <div className="answer">
      {parts.map((part, i) =>
        i % 2 === 1 ? (
          <pre key={i}>
            <code>{part.replace(/\n$/, "")}</code>
          </pre>
        ) : (
          part
            .split(/\n{2,}/)
            .map((block) => block.trim())
            .filter(Boolean)
            .map((block, j) => textBlock(block, `${i}-${j}`, props))
        ),
      )}
    </div>
  );
}
