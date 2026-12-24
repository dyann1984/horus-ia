import type { Metadata } from "next";
import { Arena } from "@/components/Arena";
import { Heading } from "@/components/Language";

export const metadata: Metadata = { title: "Benchmark Arena" };

export default function Page() {
  return (
    <div className="page">
      <Heading note="Mediciones internas de HORUS, leídas de los archivos de cada campaña. Ninguna es una puntuación oficial del concurso PLE.">Benchmark Arena</Heading>
      <Arena />
    </div>
  );
}
