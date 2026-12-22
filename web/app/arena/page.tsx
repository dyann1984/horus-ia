import type { Metadata } from "next";
import { Arena } from "@/components/Arena";

export const metadata: Metadata = { title: "Benchmark Arena" };

export default function Page() {
  return (
    <div className="page">
      <h1>Benchmark Arena</h1>
      <p className="mt-3 max-w-[65ch] text-ash">Mediciones internas de HORUS, leídas de los archivos de cada campaña. Ninguna es una puntuación oficial del concurso PLE.</p>
      <Arena />
    </div>
  );
}
