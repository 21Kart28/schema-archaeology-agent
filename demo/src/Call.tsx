import { Fragment, useState } from "react";
import type { ToolCall } from "./data.ts";
import { plural } from "./format.ts";

// One tool call and its result, in a form a person can read.

/** The call in plain words. */
export function sayCall({ name, input }: ToolCall): string {
  const text = (key: string) => String(input[key] ?? "?");
  switch (name) {
    case "list_tables": return "Lists the tables";
    case "describe_table": return `Looks at the columns of ${text("table")}`;
    case "sample_rows": return `Looks at a few rows of ${text("table")}`;
    case "run_select": return "Runs a query";
    case "record_relationship":
      return `Claims ${text("from_column")} refers to ${text("to_column")}${input.when ? ` when ${text("when")}` : ""}`;
    case "record_issue": return `Reports a problem in ${text("table")}`;
    case "retract_claim": return `Takes back claim ${text("id")}`;
    case "finish": return "Finishes, with a summary";
    default: return `Calls ${name.replace(/_/g, " ")}`;
  }
}

/** A tool call's arguments. SQL gets a code block, the rest a list. */
export function Input({ call }: { call: ToolCall }) {
  const { query, evidence_query, ...rest } = call.input;
  const sql = (query ?? evidence_query) as string | undefined;
  const inTitle = ["table", "from_column", "to_column", "when"];
  const args = Object.entries(rest).filter(([key]) => !inTitle.includes(key) || !sayCall(call).includes(String(rest[key])));
  return (
    <>
      {args.length > 0 && (
        <dl className="args">
          {args.map(([key, value]) => (
            <div key={key}><dt>{key.replace(/_/g, " ")}</dt><dd>{String(value).replace(/_/g, key === "kind" ? " " : "_")}</dd></div>
          ))}
        </dl>
      )}
      {sql && <Sql text={sql} />}
    </>
  );
}

const KEYWORDS = /\b(SELECT|FROM|WHERE|JOIN|LEFT|RIGHT|INNER|OUTER|ON|USING|GROUP BY|ORDER BY|HAVING|LIMIT|UNION ALL|UNION|WITH|AS|AND|OR|NOT|IN|EXISTS|IS|NULL|LIKE|BETWEEN|CASE|WHEN|THEN|ELSE|END|DISTINCT|OVER|PARTITION BY|EXCEPT|INTERSECT)\b/gi;

export function Sql({ text }: { text: string }) {
  // split() with a group keeps the keywords, at the odd places
  return (
    <pre className="sql"><code>
      {text.trim().split(KEYWORDS).map((part, i) => (i % 2 ? <b key={i}>{part}</b> : <Fragment key={i}>{part}</Fragment>))}
    </code></pre>
  );
}

interface Rows { columns: string[]; rows: unknown[][]; truncated?: boolean; note?: string }

/** Tool results are JSON: rows from a query, a list of tables, or one table's columns. */
function readRows(text: string): Rows | null {
  let data;
  try { data = JSON.parse(text); } catch { return null; } // plain text such as "accepted."
  if (Array.isArray(data?.columns) && Array.isArray(data?.rows)) return data;
  const list = Array.isArray(data) ? data : data?.columns;
  if (!Array.isArray(list) || !list.length || typeof list[0] !== "object") return null;
  const columns = Object.keys(list[0]);
  const key = data.primary_key?.length ? `Primary key: ${data.primary_key.join(", ")}.` : undefined;
  return { columns, rows: list.map((item) => columns.map((c) => item[c])), note: key };
}

const FIRST = 8;

export function Result({ text }: { text: string }) {
  const [all, setAll] = useState(false);
  const table = readRows(text);
  if (!table) return <p className="result">{text.length > 1500 && !all ? <>{text.slice(0, 1500)} <button className="link" onClick={() => setAll(true)}>Show the rest</button></> : text}</p>;
  if (table.rows.length === 0) return <p className="result">No rows.</p>;
  const rows = all ? table.rows : table.rows.slice(0, FIRST);
  return (
    <>
      <div className="scroll" tabIndex={0} role="region" aria-label="Rows that came back">
        <table className="rows">
          <thead><tr>{table.columns.map((c, i) => <th key={i} scope="col">{c}</th>)}</tr></thead>
          <tbody>
            {rows.map((row, i) => (
              <tr key={i}>{row.map((v, j) => <td key={j}>{v === null ? <i>null</i> : String(v)}</td>)}</tr>
            ))}
          </tbody>
        </table>
      </div>
      {(table.rows.length > FIRST || table.truncated || table.note) && (
        <p className="quiet small">
          {table.note}{" "}
          {table.rows.length > FIRST && (
            <button className="link" onClick={() => setAll(!all)}>
              {all ? "Show fewer rows" : `Show all ${plural(table.rows.length, "row")}`}
            </button>
          )}{" "}
          {table.truncated && "The query matched more rows than the model was shown."}
        </p>
      )}
    </>
  );
}
