import type { Metadata } from "next";
import { Suspense } from "react";
import { RunDetails } from "@/components/run-details";
import { Loading } from "@/components/ui";

export const metadata: Metadata = { title: "Run" };

export default function RunPage() {
  return (
    <Suspense fallback={<Loading />}>
      <RunDetails />
    </Suspense>
  );
}
