import type { Metadata } from "next";
import { Network } from "@/components/Network";

export const metadata: Metadata = { title: "Agent Network" };

export default function Page() {
  return (
    <div className="page">
      <h1>Agent Network</h1>
      <p className="mb-8 mt-3 max-w-[65ch] text-ash">Un problema entra por HORUS CORE, pasa por los especialistas y solo sale si AEGIS y OSIRIS lo revisan. El estado de cada agente se mide ejecutando sus calculadoras.</p>
      <Network />
    </div>
  );
}
