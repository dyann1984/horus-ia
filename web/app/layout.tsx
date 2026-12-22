import type { Metadata, Viewport } from "next";
import { Aleo, Hanken_Grotesk } from "next/font/google";
import Link from "next/link";
import { Eye } from "@/components/Eye";
import { Nav } from "@/components/Nav";
import "./globals.css";

const aleo = Aleo({ subsets: ["latin"], variable: "--font-aleo", display: "swap" });
const hanken = Hanken_Grotesk({ subsets: ["latin"], variable: "--font-hanken", display: "swap" });

export const metadata: Metadata = {
  title: { default: "HORUS IA — ANURYX SYSTEMS", template: "%s — HORUS IA" },
  description: "Motor de ingeniería que calcula con unidades, muestra su método y somete cada resultado a seis comprobaciones.",
};
export const viewport: Viewport = { themeColor: "#0a0b0d" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es" className={`${aleo.variable} ${hanken.variable}`}>
      <body className="flex min-h-dvh flex-col">
        <a href="#contenido" className="sr-only focus:not-sr-only focus:!absolute focus:!z-50 focus:!bg-gold focus:!p-3 focus:!text-obsidian">Ir al contenido</a>
        <header className="border-b border-seam">
          <div className="mx-auto flex max-w-[80rem] flex-wrap items-center gap-x-8 px-5 pt-3 lg:pt-0">
            <Link href="/" className="flex min-h-11 items-center gap-3 no-underline">
              <Eye className="h-8 w-auto" title="" />
              <span className="font-display text-lg font-semibold">HORUS IA</span>
            </Link>
            <Nav />
          </div>
        </header>
        <main id="contenido" className="flex-1">{children}</main>
        <footer className="border-t border-seam">
          <div className="mx-auto flex max-w-[80rem] flex-wrap justify-between gap-x-10 gap-y-3 px-5 py-8 text-[0.95rem] text-ash">
            <p className="max-w-[60ch]">HORUS IA V7 RA, de ANURYX SYSTEMS. Es una comprobación automática: no sustituye la revisión y firma de un profesional responsable.</p>
            <a href="/api/docs" className="underline">Documentación de la API</a>
          </div>
        </footer>
      </body>
    </html>
  );
}
