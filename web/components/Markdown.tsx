import { Fragment, type ReactNode } from "react";

/** The small part of Markdown that model replies use, built as React elements: nothing is ever inserted as HTML. */
function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((s, i) =>
    s.startsWith("**") && s.length > 4 ? <strong key={i}>{s.slice(2, -2)}</strong>
    : s.startsWith("`") && s.length > 2 ? <code key={i}>{s.slice(1, -1)}</code> : <Fragment key={i}>{s}</Fragment>);
}

export function Markdown({ text }: { text: string }) {
  const lines = text.replaceAll("\r", "").split("\n"), out: ReactNode[] = [];
  for (let i = 0; i < lines.length; ) {
    const take = (test: (l: string) => boolean) => { const from = i; while (i < lines.length && test(lines[i])) i++; return lines.slice(from, i); };
    const l = lines[i];
    if (!l.trim()) { i++; continue; }
    if (l.startsWith("```")) {
      i++; const body = take((x) => !x.startsWith("```")); i++;
      out.push(<pre key={i}>{body.join("\n")}</pre>);
    } else if (/^\s*\|.*\|\s*$/.test(l)) {
      const rows = take((x) => /^\s*\|/.test(x)).filter((x) => !/^[\s|:-]+$/.test(x)).map((x) => x.trim().replace(/^\||\|$/g, "").split("|"));
      out.push(<div key={i} className="overflow-x-auto"><table className="data"><thead><tr>{rows[0]?.map((c, k) => <th key={k}>{inline(c.trim())}</th>)}</tr></thead>
        <tbody>{rows.slice(1).map((r, k) => <tr key={k}>{r.map((c, m) => <td key={m}>{inline(c.trim())}</td>)}</tr>)}</tbody></table></div>);
    } else if (/^#{1,4} /.test(l)) {
      i++; out.push(<h3 key={i}>{inline(l.replace(/^#+ /, ""))}</h3>);
    } else if (/^\s*[-*] /.test(l)) {
      out.push(<ul key={i}>{take((x) => /^\s*[-*] /.test(x)).map((x, k) => <li key={k}>{inline(x.replace(/^\s*[-*] /, ""))}</li>)}</ul>);
    } else if (/^\s*\d+[.)] /.test(l)) {
      out.push(<ol key={i}>{take((x) => /^\s*\d+[.)] /.test(x)).map((x, k) => <li key={k}>{inline(x.replace(/^\s*\d+[.)] /, ""))}</li>)}</ol>);
    } else {
      const from = i++;
      while (i < lines.length && lines[i].trim() && !/^(\s*[-*] |\s*\d+[.)] |#{1,4} |```|\s*\|)/.test(lines[i])) i++;
      out.push(<p key={i}>{inline(lines.slice(from, i).join(" "))}</p>);
    }
  }
  return <div className="prose-answer [overflow-wrap:anywhere]">{out}</div>;
}
