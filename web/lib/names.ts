"use client";

import { createContext, useContext } from "react";
import { label } from "./format";

/** The calculator whose quantities are on screen. */
export const InCalc = createContext("");
export const useLabel = () => {
  const calc = useContext(InCalc);
  return (key: string, parent = "") => label(key, parent, calc);
};
