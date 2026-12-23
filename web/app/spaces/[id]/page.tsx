import type { Metadata } from "next";
import { SpaceView } from "@/components/Spaces";

export const metadata: Metadata = { title: "Módulo de trabajo" };

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  return <div className="page"><SpaceView id={(await params).id} /></div>;
}
