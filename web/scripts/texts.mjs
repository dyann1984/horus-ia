// Every text of the interface, read from its source: `node scripts/texts.mjs` prints one JSON string per line.
// A template becomes a pattern: `${n} pasos en ${t}` is "{0} pasos en {1}".
import fs from "node:fs";
import path from "node:path";
import ts from "typescript";

const SKIP_PROPS = new Set(["className", "id", "href", "src", "d", "style", "type", "name", "key", "role", "htmlFor", "autoComplete", "viewBox", "transform", "fill", "stroke", "points", "variable", "rel", "target", "inputMode", "accept", "fontFamily", "strokeDasharray", "textAnchor", "patternUnits", "gradientUnits", "path"]);
const WORD = /\p{L}{2,}/u;
const natural = (s) => {
  const t = s.replace(/\{\d+\}/g, " ").trim();
  if (!WORD.test(t) || /^(https?:|\/|#|\.|@|var\(|M\{|[a-z-]+\/)/.test(t)) return false;
  if (/[áéíóúñ¿¡Á-ÚÑ]/.test(t)) return true;
  if (/^[a-z0-9_-]+$/.test(t) || /^[a-z]+([A-Z][a-z]*)+$/.test(t)) return false;
  if (/(^|\s)(flex|grid|block|hidden|text-|bg-|border|min-|max-|px-|py-|size-|btn|absolute|relative|space-|gap-|sm:|lg:|w-|h-|col-|mt-|truncate|font-|panel|node|halo|signal|arrive|cut|aria-|hover:)/.test(t)) return false;
  return /^[A-ZÁ-Ú]/.test(t) || /\s/.test(t) || /[,.:;()]/.test(t);
};
export function texts(file) {
  const src = ts.createSourceFile(file, fs.readFileSync(file, "utf8"), ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX), out = new Set();
  const add = (s) => { const t = s.replace(/\s+/g, " ").trim(); if (natural(t)) out.add(t); };
  const visit = (n) => {
    if (ts.isImportDeclaration(n) || ts.isTypeNode(n) || ts.isExportDeclaration(n)) return;
    if (ts.isJsxAttribute(n) && SKIP_PROPS.has(n.name.getText())) { if (n.name.getText() !== "className") return; return; }
    if (ts.isCallExpression(n) && /^(document\.|window\.|localStorage|sessionStorage|new RegExp|console)/.test(n.expression.getText()) && !/createElement/.test(n.expression.getText())) return n.arguments.forEach((a) => ts.isArrowFunction(a) && visit(a));
    if (ts.isBinaryExpression(n) && /^(===|!==)$/.test(n.operatorToken.getText())) { visit(n.left.kind === ts.SyntaxKind.StringLiteral ? n.right : n.left); return; }
    if (ts.isJsxText(n)) {
      const raw = n.text.split(/\n/).map((l, i, a) => (i ? l.trimStart() : l)).map((l, i, a) => (i < a.length - 1 ? l.trimEnd() : l)).filter((l) => l.trim()).join(" ");
      add(raw.replace(/&nbsp;/g, "\u00a0").replace(/&amp;/g, "&").replace(/&quot;/g, '"'));
    } else if (ts.isStringLiteral(n) || ts.isNoSubstitutionTemplateLiteral(n)) add(n.text);
    else if (ts.isTemplateExpression(n)) {
      add(n.head.text + n.templateSpans.map((s, i) => `{${i}}${s.literal.text}`).join(""));
      n.templateSpans.forEach((s) => visit(s.expression));
    } else ts.forEachChild(n, visit);
  };
  visit(src);
  return [...out];
}
const root = path.resolve(import.meta.dirname, "..");
export const files = () => ["components", "lib", "app"].flatMap((d) => fs.readdirSync(path.join(root, d), { recursive: true }).map((f) => path.join(root, d, f))).filter((f) => /\.tsx?$/.test(f));
if (process.argv[1] === import.meta.filename) {
  const seen = new Set();
  for (const f of files()) { const new_ = texts(f).filter((t) => !seen.has(t)); new_.forEach((t) => seen.add(t)); if (new_.length) console.log(`## ${path.basename(f)}\n` + new_.map((t) => JSON.stringify(t)).join("\n")); }
}
