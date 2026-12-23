import type { Metadata } from "next";
import { NewProject } from "@/components/NewProject";

export const metadata: Metadata = { title: "Iniciar proyecto" };

export default function Page() {
  return <div className="page"><h1>Iniciar proyecto</h1><NewProject /></div>;
}
