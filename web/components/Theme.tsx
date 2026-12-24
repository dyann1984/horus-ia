"use client";

import { useEffect, useState } from "react";
import { Icon } from "./Icon";

/** small: only the icon, for the bar at the top. */
export function Theme({ small = false }: { small?: boolean }) {
  const [mode, setMode] = useState<"light" | "dark">("light");
  useEffect(() => setMode(document.documentElement.dataset.theme === "dark" ? "dark" : "light"), []);
  const flip = () => {
    const next = mode === "light" ? "dark" : "light";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("horus-theme", next); } catch { /* it lasts until the page closes */ }
    setMode(next);
  };
  const name = mode === "light" ? "Modo oscuro" : "Modo claro";
  return <button onClick={flip} title={small ? name : undefined} className={small ? "grid size-11 place-items-center text-ash hover:text-platinum" : "flex min-h-11 items-center gap-2.5 px-1.5 text-left hover:text-gold"}><Icon name={mode === "light" ? "moon" : "sun"} /><span className={small ? "sr-only" : ""}>{name}</span></button>;
}
