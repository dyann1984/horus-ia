import type { Metadata } from "next";
import { NetworkView } from "@/components/NetworkView";

export const metadata: Metadata = { title: "Red multiagente" };

export default function Page() {
  return (
    <div className="page">
      <h1>Red multiagente</h1>
      <p className="mt-2 max-w-[62ch] text-ash">HORUS CORE reparte el trabajo. Cada línea se enciende con un evento que envía el servidor.</p>
      <NetworkView />
    </div>
  );
}
