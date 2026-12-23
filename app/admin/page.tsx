import type { Metadata } from "next";
import { Admin } from "@/components/Admin";

export const metadata: Metadata = { title: "Admin", robots: { index: false } };

export default function Page() {
  return <div className="page"><h1>Admin</h1><Admin /></div>;
}
