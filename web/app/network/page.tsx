import type { Metadata } from "next";
import { AgentNetwork } from "@/components/ProjectPick";

export const metadata: Metadata = { title: "HORUS Agent Network" };

export default function Page() {
  return (
    <div className="page">
      <h1>HORUS Agent Network</h1>
      <p className="mt-2 max-w-[62ch] text-ash">Qué especialista hizo cada tarea, con qué herramienta y qué entregó al siguiente. Todo sale del registro del servidor.</p>
      <AgentNetwork />
    </div>
  );
}
