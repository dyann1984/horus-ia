/** Inline formulas: $x^2$ or \(x^2\). Money is not a formula: "$50 y $60" has a space before the second sign. */
export const MATH = /(\$(?=\S)(?:[^$\n]*[^\s$\\])\$(?!\d)|\\\([^\n]+?\\\))/g;

/** The cells of a table row. A bar inside a formula, as in $|V|$, does not end the cell. */
export const cells = (row: string) =>
  row.trim().replace(MATH, (m) => m.replaceAll("|", "\u0000")).replace(/^\||\|$/g, "").split("|").map((c) => c.replaceAll("\u0000", "|").trim());
