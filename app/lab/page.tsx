import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { Waiting } from "@/components/Bits";
import { Lab } from "@/components/Lab";

export const metadata: Metadata = { title: "Laboratorio" };

export default function Page() {
  return (
    <div className="page">
      <h1>Laboratorio</h1>
      <p className="mt-2 max-w-[62ch] text-ash">Las 27 calculadoras del motor, una por una, y la búsqueda en documentos. La <Link href="/arena" className="underline">Benchmark Arena</Link> mide el motor completo.</p>
      <Suspense fallback={<Waiting />}><Lab /></Suspense>
    </div>
  );
}
