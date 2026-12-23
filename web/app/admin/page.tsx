import type { Metadata } from "next";
import { Admin } from "@/components/Admin";
import { Heading } from "@/components/Language";

export const metadata: Metadata = { title: "Admin", robots: { index: false } };

export default function Page() {
  return <div className="page"><Heading>Admin</Heading><Admin /></div>;
}
