import type { Metadata } from "next";
import { Center } from "@/components/Center";

export const metadata: Metadata = { title: "Command Center" };

export default function Page() {
  return <div className="page"><h1>Command Center</h1><Center /></div>;
}
