import Link from "next/link";
import { Capabilities } from "@/components/Capabilities";
import { GatesKey } from "@/components/Gates";
import { LiveBeam } from "@/components/LiveBeam";

export default function Home() {
  return (
    <>
      <section className="mx-auto max-w-[80rem] px-5 pb-14 pt-8">
        <div className="mb-8 flex flex-wrap items-end justify-between gap-x-12 gap-y-5">
          <div className="max-w-[44rem]">
            <h1>HORUS IA calcula ingeniería y comprueba su propia respuesta</h1>
            <p className="mt-3 text-lg text-ash">Esta viga se resuelve en el servidor cada vez que mueves la carga. Cada parte del ojo se enciende cuando el resultado pasa una comprobación.</p>
          </div>
          <Link href="/lab" className="btn btn-main">Abrir el laboratorio</Link>
        </div>
        <LiveBeam />
      </section>

      <section className="border-t border-seam bg-slab">
        <div className="mx-auto max-w-[80rem] px-5 py-16">
          <h2 className="max-w-[24ch]">Seis comprobaciones, seis partes del ojo</h2>
          <p className="mb-10 mt-3 max-w-[62ch] text-ash">AEGIS revisa cada resultado antes de mostrarlo. Si una falla, el resultado se marca como rechazado. En el ojo, dorado significa correcta, línea discontinua que falta un dato y contorno que no aplica.</p>
          <GatesKey />
        </div>
      </section>

      <section className="mx-auto max-w-[80rem] px-5 py-16">
        <h2>Lo que puede calcular hoy</h2>
        <p className="mb-8 mt-3 max-w-[62ch] text-ash">Todas funcionan sin modelo de lenguaje: la misma entrada da siempre la misma salida, con su fórmula y sus referencias.</p>
        <Capabilities />
      </section>

      <section className="border-t border-seam">
        <div className="mx-auto grid max-w-[80rem] gap-10 px-5 py-16 md:grid-cols-2">
          <div>
            <h2>Lo que todavía no logra</h2>
            <p className="mt-3 max-w-[60ch]">En las dos pruebas piloto con una tarea del concurso PLE, HORUS obtuvo 0 puntos. Calcular bien no basta para entregar un proyecto completo, y los resultados están publicados junto a los buenos.</p>
            <Link href="/arena" className="btn mt-5">Ver todos los resultados</Link>
          </div>
          <div>
            <h2>Quién lo construye</h2>
            <p className="mt-3 max-w-[60ch]">ANURYX SYSTEMS desarrolla HORUS IA con un presupuesto de 0 USD: solo admite proveedores de modelos gratuitos, y se detiene cuando su cuota termina.</p>
            <Link href="/command-center" className="btn mt-5">Ver el estado del sistema</Link>
          </div>
        </div>
      </section>
    </>
  );
}
