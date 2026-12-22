import type { Metadata } from "next";
import { Suspense } from "react";
import { DemoBanner } from "@/components/demo-banner";
import { ActiveNav, NavLinks } from "@/components/nav";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "PurpleLoop", template: "%s | PurpleLoop" },
  description: "An attack-and-defend lab for AI agents.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-page text-ink antialiased">
        <header className="border-b border-line bg-surface">
          <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
            <span className="font-semibold">
              <span className="text-accent">Purple</span>Loop
            </span>
            <Suspense fallback={<NavLinks />}>
              <ActiveNav />
            </Suspense>
            <span className="ml-auto text-xs text-muted">
              Fictional company, mock tools, fake secrets
            </span>
          </div>
        </header>
        <DemoBanner />
        <main className="mx-auto max-w-7xl px-4 py-6">{children}</main>
      </body>
    </html>
  );
}
