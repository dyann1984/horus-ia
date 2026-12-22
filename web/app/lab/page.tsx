import type { Metadata } from "next";
import { Suspense } from "react";
import { Waiting } from "@/components/Bits";
import { Lab } from "@/components/Lab";

export const metadata: Metadata = { title: "Intelligence Lab" };

export default function Page() {
  return (
    <div className="page">
      <h1>Intelligence Lab</h1>
      <Suspense fallback={<Waiting />}><Lab /></Suspense>
    </div>
  );
}
