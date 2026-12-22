import type { Metadata } from "next";
import { Bricolage_Grotesque } from "next/font/google";
import Link from "next/link";
import { Suspense } from "react";
import { ActiveNav, NavLinks } from "@/components/nav";
import "./globals.css";

const display = Bricolage_Grotesque({ subsets: ["latin"], variable: "--font-bricolage" });

export const metadata: Metadata = {
  title: { default: "PurpleLoop", template: "%s | PurpleLoop" },
  description: "Attack your AI agent, defend it, and learn from every breach.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={display.variable}>
      <body className="min-h-screen bg-page text-ink antialiased">
        <header className="border-b border-line bg-surface">
          <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
            <Link href="/" className="font-semibold">
              <span className="text-accent">Purple</span>Loop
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
