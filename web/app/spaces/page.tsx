import type { Metadata } from "next";
import { SpaceList } from "@/components/Spaces";

export const metadata: Metadata = { title: "Módulos de trabajo" };

export default function Page() {
  return (
    <div className="page">
      <h1>Módulos de trabajo</h1>
      <p className="mt-2 max-w-[62ch] text-ash">Cada módulo muestra lo que funciona hoy, lo que necesita un modelo de lenguaje y lo que sigue pendiente.</p>
      <SpaceList />
    </div>
  );
}
