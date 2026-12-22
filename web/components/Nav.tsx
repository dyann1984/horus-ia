"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const PAGES = [
  ["/command-center", "Command Center"], ["/lab", "Intelligence Lab"], ["/agents", "Agent Network"],
  ["/arena", "Benchmark Arena"], ["/admin", "Admin"],
];

export function Nav() {
  const path = usePathname();
  return (
    <nav aria-label="Secciones" className="-mx-5 max-w-[100vw] overflow-x-auto px-5 lg:mx-0 lg:ml-auto lg:px-0">
      <ul className="flex gap-6">
        {PAGES.map(([href, name]) => (
          <li key={href}>
            <Link href={href} aria-current={path === href ? "page" : undefined}
              className="flex min-h-12 items-center whitespace-nowrap border-b-2 border-transparent text-ash no-underline hover:text-platinum aria-[current=page]:border-gold aria-[current=page]:text-platinum lg:min-h-16">
              {name}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
