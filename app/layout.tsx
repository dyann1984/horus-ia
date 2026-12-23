import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import { Shell } from "@/components/Shell";
import "katex/dist/katex.min.css";
import "./globals.css";

const archivo = localFont({ src: "./fonts/archivo.woff2", variable: "--font-archivo", weight: "100 900", declarations: [{ prop: "font-stretch", value: "62% 125%" }], display: "swap" });

export const metadata: Metadata = {
  title: { default: "HORUS Engineering Intelligence | ANURYX SYSTEMS", template: "%s | HORUS" },
  description: "De una idea a un proyecto de ingeniería verificable: anteproyecto, cantidades, presupuesto y programa de obra, con cada cálculo comprobado.",
};
export const viewport: Viewport = { themeColor: [{ media: "(prefers-color-scheme: light)", color: "#f5f7fa" }, { media: "(prefers-color-scheme: dark)", color: "#101820" }], interactiveWidget: "resizes-content" };

// before the first paint, so that nobody sees the other mode flash
const theme = `try{var t=localStorage.getItem("horus-theme")}catch(e){}document.documentElement.dataset.theme=t||(matchMedia("(prefers-color-scheme: light)").matches?"light":"dark")`;

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es" className={archivo.variable} data-theme="dark" suppressHydrationWarning>
      <head><script dangerouslySetInnerHTML={{ __html: theme }} /></head>
      <body>
        <a href="#contenido" className="sr-only focus:not-sr-only focus:!absolute focus:!z-50 focus:!bg-gold-mark focus:!p-3 focus:!text-ink">Ir al contenido</a>
        <Shell>{children}</Shell>
      </body>
    </html>
  );
}
