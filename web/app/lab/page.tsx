import type { Metadata } from "next";
import { Suspense } from "react";
import { Waiting } from "@/components/Bits";
import { Lab, LabHeading } from "@/components/Lab";

export const metadata: Metadata = { title: "Laboratorio" };

export default function Page() {
  return (
    <div className="page">
      <LabHeading />
      <Suspense fallback={<Waiting />}><Lab /></Suspense>
    </div>
  );
}
