/** Inline formulas: $x^2$ or \(x^2\). Money is not a formula: "$50 y $60" has a space before the second sign. */
export const MATH = /(\$(?=\S)(?:[^$\n]*[^\s$\\])\$(?!\d)|\\\([^\n]+?\\\))/g;
