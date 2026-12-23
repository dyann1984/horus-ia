import type { Metadata } from "next";
import { ProjectList } from "@/components/ProjectList";

export const metadata: Metadata = { title: "Proyectos" };

export default function Page() {
  return <div className="page"><h1>Proyectos</h1><ProjectList /></div>;
}
