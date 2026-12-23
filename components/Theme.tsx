"use client";

import { useEffect, useState } from "react";
import { Icon } from "./Icon";

export function Theme() {
  const [mode, setMode] = useState<"light" | "dark">("dark");
  useEffect(() => setMode(document.documentElement.dataset.theme === "light" ? "light" : "dark"), []);
  const flip = () => {
    const next = mode === "light" ? "dark" : "light";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("horus-theme", next); } catch { /* it lasts until the page closes */ }
    setMode(next);
  };
  return <button onClick={flip} className="flex min-h-11 w-full items-center gap-2.5 px-1.5 text-left hover:text-gold"><Icon name={mode === "light" ? "moon" : "sun"} />{mode === "light" ? "Modo oscuro" : "Modo claro"}</button>;
}
