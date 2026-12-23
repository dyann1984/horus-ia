import type { Metadata } from "next";
import { Heading } from "@/components/Language";
import { ProjectList } from "@/components/ProjectList";

export const metadata: Metadata = { title: "Proyectos" };

export default function Page() {
  return <div className="page"><Heading>Proyectos</Heading><ProjectList /></div>;
}
