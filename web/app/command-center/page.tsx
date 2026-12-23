import type { Metadata } from "next";
import { Center } from "@/components/Center";
import { Heading, Section } from "@/components/Language";
import { Operations } from "@/components/Operations";

export const metadata: Metadata = { title: "Centro de operaciones" };

export default function Page() {
  return <div className="page"><Heading>Centro de operaciones</Heading><Operations /><Section className="mt-12 border-t border-seam pt-8">Motor y recursos</Section><Center /></div>;
}
