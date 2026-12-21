import type { Metadata } from "next";
import { Policies } from "@/components/policies";
import { PageHeader } from "@/components/ui";

export const metadata: Metadata = { title: "Policies" };

export default function PoliciesPage() {
  return (
    <>
      <PageHeader title="Policies">
        The rules in force, and every rule the learning loop proposed with the test results that
        decided whether it was accepted.
      </PageHeader>
      <Policies />
    </>
  );
}
