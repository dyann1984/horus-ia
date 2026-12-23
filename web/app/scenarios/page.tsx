import type { Metadata } from "next";
import { Heading } from "@/components/Language";
import { Scenarios } from "@/components/ProjectPick";

export const metadata: Metadata = { title: "Scenario Lab" };

export default function Page() {
  return (
    <div className="page">
      <Heading note="Cambia materiales, sistema, medidas o cuadrillas y mira qué pasa con el costo, el plazo y las incompatibilidades.">HORUS Scenario Lab</Heading>
      <Scenarios />
    </div>
  );
}
