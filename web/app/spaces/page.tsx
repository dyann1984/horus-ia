import type { Metadata } from "next";
import { Areas } from "@/components/Areas";
import { Heading, Section } from "@/components/Language";
import { SpaceList } from "@/components/Spaces";

export const metadata: Metadata = { title: "Especialidades" };

export default function Page() {
  return (
    <div className="page">
      <Heading note="Lo que cada área resuelve hoy y lo que sigue en desarrollo.">Especialidades</Heading>
      <Areas />
      <Section className="mt-14" note="Para problemas puntuales, fuera de un proyecto.">Módulos de consulta</Section>
      <SpaceList />
    </div>
  );
}
