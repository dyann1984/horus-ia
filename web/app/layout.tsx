import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import { LanguageProvider, Skip } from "@/components/Language";
import { Shell } from "@/components/Shell";
import "katex/dist/katex.min.css";
import "./globals.css";

const archivo = localFont({ src: "./fonts/archivo.woff2", variable: "--font-archivo", weight: "100 900", declarations: [{ prop: "font-stretch", value: "62% 125%" }], display: "swap" });

export const metadata: Metadata = {
  title: { default: "HORUS Engineering Intelligence | ANURYX SYSTEMS", template: "%s | HORUS" },
  description: "De una idea a un proyecto de ingeniería verificable: anteproyecto, cantidades, presupuesto y programa de obra, con cada cálculo comprobado.",
};
export const viewport: Viewport = { themeColor: [{ media: "(prefers-color-scheme: light)", color: "#0b1b33" }, { media: "(prefers-color-scheme: dark)", color: "#0b1b33" }], interactiveWidget: "resizes-content" };

// before the first paint, so that nobody sees the other mode flash
const theme = `try{var t=localStorage.getItem("horus-theme")}catch(e){}document.documentElement.dataset.theme=t||(matchMedia("(prefers-color-scheme: light)").matches?"light":"dark")`;

// the page is served in Spanish: whoever reads English waits for the texts instead of seeing them change (3 s at most)
const language = `;(function(d){var l;try{l=localStorage.getItem("horus-lang")}catch(e){}var n=navigator.languages||[navigator.language];if(!l)l=n.some(function(x){return/^es/i.test(x)})||!n.some(function(x){return/^en/i.test(x)})?"es":"en";d.lang=l;if(l==="en"){d.classList.add("wait-lang");setTimeout(function(){d.classList.remove("wait-lang")},3000)}})(document.documentElement)`;

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es" className={archivo.variable} data-theme="light" suppressHydrationWarning>
      <head><script dangerouslySetInnerHTML={{ __html: theme + language }} /></head>
      <body>
        <LanguageProvider><Skip /><Shell>{children}</Shell></LanguageProvider>
      </body>
    </html>
  );
}
