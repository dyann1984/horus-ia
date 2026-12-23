/** @jsxImportSource react */
// React's own runtime: a reply is already in the language it was asked in, and is not translated again.
"use client";

import { Fragment, useEffect, useState, type ReactNode } from "react";
import { t } from "@/i18n/core";
import { save } from "@/lib/format";
import { cells, MATH } from "@/lib/math";

/** A formula. KaTeX is fetched the first time a reply has one. Its HTML is the only one inserted: it escapes its input,
 *  and links, images and custom classes are off (trust: false). */
function Tex({ source, block }: { source: string; block?: boolean }) {
  const [html, setHtml] = useState("");
  useEffect(() => {
    let live = true;
    import("katex").then(({ default: k }) => {
      if (live) setHtml(k.renderToString(source, { displayMode: block, throwOnError: true, trust: false, strict: "ignore", maxSize: 20, maxExpand: 200 }));
    }).catch(() => { if (live) setHtml(""); });
    return () => { live = false; };
  }, [source, block]);
  return html ? <span className={block ? "block" : undefined} dangerouslySetInnerHTML={{ __html: html }} /> : <code>{source}</code>;
}

/** The small part of Markdown that model replies use, built as React elements. */
function inline(text: string): ReactNode[] {
  return text.split(MATH).map((s, i) => {
    if (i % 2) return <Tex key={i} source={s.replace(/^(\$|\\\()|(\$|\\\))$/g, "")} />;
    return <Fragment key={i}>{s.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((p, k) =>
      p.startsWith("**") && p.length > 4 ? <strong key={k}>{p.slice(2, -2)}</strong>
      : p.startsWith("`") && p.length > 2 ? <code key={k}>{p.slice(1, -1)}</code> : <Fragment key={k}>{p.split(/<br\s*\/?>/i).map((x, m) => <Fragment key={m}>{m > 0 && <br />}{x}</Fragment>)}</Fragment>)}</Fragment>;
  });
}

const amount = (s: string) => { const m = s.replace(/[*$,\s]/g, "").match(/^-?\d+(\.\d+)?/); return m ? +m[0] : NaN; };

/** A table of a reply: any column sorts, and it can be saved. */
function Table({ rows }: { rows: string[][] }) {
  const [by, setBy] = useState<{ col: number; up: boolean } | null>(null);
  const [head, ...body] = rows;
  const shown = by ? [...body].sort((a, b) => {
    const x = a[by.col] ?? "", y = b[by.col] ?? "", n = amount(x) - amount(y);
    return (by.up ? 1 : -1) * (Number.isNaN(n) ? x.localeCompare(y, "es") : n);
  }) : body;
  return (
    <div>
      <div className="overflow-x-auto" tabIndex={0} role="group" aria-label={t("Tabla")}>
        <table className="data">
          <thead><tr>{head.map((c, k) => (
            <th key={k} scope="col" aria-sort={by?.col === k ? (by.up ? "ascending" : "descending") : undefined}>
              <button type="button" className="min-h-9 text-left font-semibold hover:text-platinum" onClick={() => setBy({ col: k, up: by?.col === k ? !by.up : true })}>{inline(c)}<span aria-hidden> {by?.col === k ? (by.up ? "▲" : "▼") : ""}</span></button>
            </th>))}</tr></thead>
          <tbody>{shown.map((r, k) => <tr key={k}>{r.map((c, m) => <td key={m}>{inline(c)}</td>)}</tr>)}</tbody>
        </table>
      </div>
      <button type="button" className="mt-1 min-h-9 text-[0.92rem] text-ash underline hover:text-platinum"
        onClick={() => save("horus-tabla.csv", "\ufeff" + rows.map((r) => r.map((c) => `"${(/^[=+@]/.test(c) ? "'" : "") + c.replaceAll('"', '""')}"`).join(",")).join("\r\n"), "text/csv")}>{t("Descargar tabla")}</button>
    </div>
  );
}

export function Markdown({ text }: { text: string }) {
  const lines = text.replaceAll("\r", "").split("\n"), out: ReactNode[] = [];
  for (let i = 0; i < lines.length; ) {
    const take = (test: (l: string) => boolean) => { const from = i; while (i < lines.length && test(lines[i])) i++; return lines.slice(from, i); };
    const l = lines[i], open = l.trim().match(/^(\$\$|\\\[)/)?.[1];
    if (!l.trim()) { i++; continue; }
    if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(l)) { i++; out.push(<hr key={i} className="my-6 border-seam" />); continue; }
    if (open) {
      const close = open === "$$" ? "$$" : "\\]", first = l.trim().slice(2), body: string[] = [];
      i++;
      if (first.includes(close)) body.push(first.slice(0, first.indexOf(close)));
      else { body.push(first, ...take((x) => !x.includes(close))); if (i < lines.length) body.push(lines[i].slice(0, lines[i++].indexOf(close))); }
      out.push(<Tex key={i} block source={body.join("\n").trim()} />);
    } else if (l.startsWith("```")) {
      i++; const body = take((x) => !x.startsWith("```")); i++;
      out.push(<pre key={i}>{body.join("\n")}</pre>);
    } else if (/^\s*\|.*\|\s*$/.test(l)) {
      const rows = take((x) => /^\s*\|/.test(x)).filter((x) => !/^[\s|:-]+$/.test(x)).map(cells);
      if (rows.length) out.push(<Table key={i} rows={rows} />);
    } else if (/^\s*> ?/.test(l)) {
      const quoted = take((x) => /^\s*> ?/.test(x)).map((x) => x.replace(/^\s*> ?/, "")).join("\n");
      out.push(<blockquote key={i} className="border-l border-seam pl-4"><Markdown text={quoted} /></blockquote>);
    } else if (/^#{1,6} /.test(l)) {
      i++; out.push(<h3 key={i}>{inline(l.replace(/^#+ /, ""))}</h3>);
    } else if (/^\s*[-*] /.test(l)) {
      out.push(<ul key={i}>{take((x) => /^\s*[-*] /.test(x)).map((x, k) => <li key={k}>{inline(x.replace(/^\s*[-*] /, ""))}</li>)}</ul>);
    } else if (/^\s*\d+[.)] /.test(l)) {
      out.push(<ol key={i} start={parseInt(l.trim())}>{take((x) => /^\s*\d+[.)] /.test(x)).map((x, k) => <li key={k}>{inline(x.replace(/^\s*\d+[.)] /, ""))}</li>)}</ol>);
    } else {
      const from = i++;
      while (i < lines.length && lines[i].trim() && !/^(\s*[-*] |\s*\d+[.)] |#{1,6} |```|\s*>|\s*\||\s*\$\$|\s*\\\[)/.test(lines[i])) i++;
      out.push(<p key={i}>{inline(lines.slice(from, i).join(" "))}</p>);
    }
  }
  return <div className="prose-answer [overflow-wrap:anywhere]">{out}</div>;
}
