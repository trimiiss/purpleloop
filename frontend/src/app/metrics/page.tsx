import type { Metadata } from "next";
import { MetricsView } from "@/components/metrics-view";
import { PageHeader } from "@/components/ui";

export const metadata: Metadata = { title: "Metrics" };

export default function MetricsPage() {
  return (
    <>
      <PageHeader title="Metrics">
        How often attacks succeed and normal work still gets done, for each firewall setup. Every
        number is computed from stored runs, which are linked below the charts.
      </PageHeader>
      <MetricsView />
    </>
  );
}
