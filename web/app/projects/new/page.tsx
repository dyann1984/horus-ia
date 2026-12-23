import type { Metadata } from "next";
import { Heading } from "@/components/Language";
import { NewProject } from "@/components/NewProject";

export const metadata: Metadata = { title: "Iniciar proyecto" };

export default function Page() {
  return <div className="page"><Heading>Iniciar proyecto</Heading><NewProject /></div>;
}
