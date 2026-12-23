import type { Metadata } from "next";
import { Intelligence } from "@/components/Intelligence";

export const metadata: Metadata = { title: "Consultas" };

export default function Page() {
  return <Intelligence />;
}
