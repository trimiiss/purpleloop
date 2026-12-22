"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const PAGES = [
  { href: "/arena", label: "Arena" },
  { href: "/attacks", label: "Attack library" },
  { href: "/policies", label: "Policies" },
  { href: "/metrics", label: "Metrics" },
];

export function NavLinks({ pathname }: { pathname?: string }) {
  return (
    <nav aria-label="Main" className="flex flex-wrap gap-1">
      {PAGES.map(({ href, label }) => (
        <Link
          key={href}
          href={href}
          aria-current={pathname === href ? "page" : undefined}
          className="rounded-md px-3 py-1.5 text-sm text-muted hover:text-ink aria-[current=page]:bg-raised aria-[current=page]:text-ink"
        >
          {label}
        </Link>
      ))}
    </nav>
  );
}

export function ActiveNav() {
  return <NavLinks pathname={usePathname()} />;
}
