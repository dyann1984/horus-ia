import type { Metadata, Viewport } from "next";
import { Hanken_Grotesk, Saira } from "next/font/google";
import { Shell } from "@/components/Shell";
import "katex/dist/katex.min.css";
import "./globals.css";

const saira = Saira({ subsets: ["latin"], axes: ["wdth"], variable: "--font-saira", display: "swap" });
const hanken = Hanken_Grotesk({ subsets: ["latin"], variable: "--font-hanken", display: "swap" });

export const metadata: Metadata = {
  title: { default: "HORUS IA | ANURYX SYSTEMS", template: "%s | HORUS IA" },
  description: "Plataforma de inteligencia artificial de ANURYX SYSTEMS: razona, coordina especialistas, calcula y muestra cómo comprobó cada respuesta.",
};
export const viewport: Viewport = { themeColor: "#04060b", interactiveWidget: "resizes-content" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es" className={`${saira.variable} ${hanken.variable}`}>
      <body>
        <a href="#contenido" className="sr-only focus:not-sr-only focus:!absolute focus:!z-50 focus:!bg-gold focus:!p-3 focus:!text-obsidian">Ir al contenido</a>
        <Shell>{children}</Shell>
      </body>
    </html>
  );
}
