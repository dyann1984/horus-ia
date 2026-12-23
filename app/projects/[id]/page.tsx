import type { Metadata } from "next";
import { Workspace } from "@/components/Workspace";

export const metadata: Metadata = { title: "Proyecto" };

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  return <Workspace id={(await params).id} />;
}
