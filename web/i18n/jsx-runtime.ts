// React's own runtime, with one addition: the texts pass through the catalogue as they are drawn.
// An element with translate="no" keeps its text: what the person wrote is never touched.
import type { ElementType, Key } from "react";
import * as React from "react/jsx-runtime";
import { t } from "./core";

export { Fragment } from "react/jsx-runtime";
export type { JSX } from "react/jsx-runtime";

const SPOKEN = ["aria-label", "title", "placeholder", "alt"];
type Props = Record<string, unknown>;

const said = (c: unknown): unknown => (typeof c === "string" ? t(c) : Array.isArray(c) && c.some((x) => typeof x === "string") ? c.map((x) => (typeof x === "string" ? t(x) : x)) : c);

export function spoken(props: Props): Props {
  if (props.translate === "no") return props;
  let out = props;
  const set = (k: string, v: unknown) => { if (v !== out[k]) { if (out === props) out = { ...props }; out[k] = v; } };
  if (props.children !== undefined) set("children", said(props.children));
  for (const k of SPOKEN) if (typeof props[k] === "string") set(k, t(props[k] as string));
  return out;
}
export const jsx = (type: ElementType, props: Props, key?: Key) => React.jsx(type, spoken(props), key);
export const jsxs = (type: ElementType, props: Props, key?: Key) => React.jsxs(type, spoken(props), key);
