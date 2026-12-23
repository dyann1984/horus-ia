import type { Metadata } from "next";
import { Areas } from "@/components/Areas";
import { SpaceList } from "@/components/Spaces";

export const metadata: Metadata = { title: "Especialidades" };

export default function Page() {
  return (
    <div className="page">
      <h1>Especialidades</h1>
      <p className="mt-2 max-w-[62ch] text-ash">Lo que cada área resuelve hoy y lo que sigue en desarrollo.</p>
      <Areas />
      <h2 className="mt-14 !text-2xl">Módulos de consulta</h2>
      <p className="mt-2 max-w-[62ch] text-ash">Para problemas puntuales, fuera de un proyecto.</p>
      <SpaceList />
    </div>
  );
}
