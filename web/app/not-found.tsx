"use client";

import Link from "next/link";
import { Heading } from "@/components/Language";

export default function NotFound() {
  return (
    <div className="page">
      <Heading note="La dirección no existe o cambió de lugar. Tus proyectos siguen guardados.">Página no encontrada</Heading>
      <p className="mt-6 flex flex-wrap gap-3"><Link href="/" className="btn btn-main">Ir al inicio</Link><Link href="/projects" className="btn">Ver proyectos</Link></p>
    </div>
  );
}
