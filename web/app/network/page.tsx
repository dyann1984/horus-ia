import type { Metadata } from "next";
import { Heading } from "@/components/Language";
import { AgentNetwork } from "@/components/ProjectPick";

export const metadata: Metadata = { title: "HORUS Agent Network" };

export default function Page() {
  return (
    <div className="page">
      <Heading note="Qué especialista hizo cada tarea, con qué herramienta y qué entregó al siguiente. Todo sale del registro del servidor.">HORUS Agent Network</Heading>
      <AgentNetwork />
    </div>
  );
}
