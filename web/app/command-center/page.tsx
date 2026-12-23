import type { Metadata } from "next";
import { Center } from "@/components/Center";
import { Operations } from "@/components/Operations";

export const metadata: Metadata = { title: "Centro de operaciones" };

export default function Page() {
  return <div className="page"><h1>Centro de operaciones</h1><Operations /><h2 className="mt-12 border-t border-seam pt-8 !text-2xl">Motor y recursos</h2><Center /></div>;
}
