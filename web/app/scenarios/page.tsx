import type { Metadata } from "next";
import { Scenarios } from "@/components/ProjectPick";

export const metadata: Metadata = { title: "Scenario Lab" };

export default function Page() {
  return (
    <div className="page">
      <h1>HORUS Scenario Lab</h1>
      <p className="mt-2 max-w-[62ch] text-ash">Cambia materiales, sistema, medidas o cuadrillas y mira qué pasa con el costo, el plazo y las incompatibilidades.</p>
      <Scenarios />
    </div>
  );
}
