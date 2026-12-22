import type { ReactNode } from "react";
import { DemoBanner } from "@/components/demo-banner";

/** The pages that show live or recorded data. The start page is outside of this group. */
export default function LabLayout({ children }: { children: ReactNode }) {
  return (
    <>
      <DemoBanner />
      <main className="mx-auto max-w-7xl px-4 py-6">{children}</main>
    </>
  );
}
