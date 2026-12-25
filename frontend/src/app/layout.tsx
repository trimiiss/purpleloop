import type { Metadata } from "next";
import { Bricolage_Grotesque } from "next/font/google";
import Link from "next/link";
import { Suspense } from "react";
import { ActiveNav, NavLinks } from "@/components/nav";
import "./globals.css";

const display = Bricolage_Grotesque({ subsets: ["latin"], variable: "--font-bricolage" });

const description = "Attack your AI agent, defend it, and learn from every breach.";

export const metadata: Metadata = {
  title: { default: "Inoculate", template: "%s | Inoculate" },
  description,
  // The picture for shared links is opengraph-image.png.
  openGraph: { title: "Inoculate", description, siteName: "Inoculate", type: "website" },
  twitter: { card: "summary_large_image" },
};

/** A small dose of the attack, held inside a shield. The same drawing as in icon.svg. */
const Logo = () => (
  <svg aria-hidden viewBox="0 0 32 32" className="size-6">
    <path
      d="M16 4.5 6.5 8v7.5c0 6 4 10 9.5 12 5.5-2 9.5-6 9.5-12V8L16 4.5Z"
      className="fill-none stroke-accent"
      strokeWidth="3"
      strokeLinejoin="round"
    />
    <circle cx="16" cy="15.5" r="3.5" className="fill-bad" />
  </svg>
);

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={display.variable}>
      <body className="min-h-screen bg-page text-ink antialiased">
        <header className="border-b border-line bg-surface">
          <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
            <Link href="/" className="flex items-center gap-2 font-semibold">
              <Logo />
              Inoculate
            </Link>
            <Suspense fallback={<NavLinks />}>
              <ActiveNav />
            </Suspense>
            <span className="ml-auto text-xs text-muted">
              Fictional company, mock tools, fake secrets
            </span>
          </div>
        </header>
        {children}
      </body>
    </html>
  );
}
