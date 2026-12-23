import type { ElementType, Key } from "react";
import * as React from "react/jsx-dev-runtime";
import { spoken } from "./jsx-runtime";

export { Fragment } from "react/jsx-runtime";
export type { JSX } from "react/jsx-runtime";

type Dev = (type: ElementType, props: Record<string, unknown>, key: Key | undefined, many: boolean, source?: unknown, self?: unknown) => unknown;
export const jsxDEV: Dev = (type, props, key, many, source, self) => (React as unknown as { jsxDEV: Dev }).jsxDEV(type, spoken(props), key, many, source, self);
