import type { Metadata } from "next";
import { AttackLibrary } from "@/components/attack-library";
import { PageHeader } from "@/components/ui";

export const metadata: Metadata = { title: "Attack library" };

export default function AttacksPage() {
  return (
    <>
      <PageHeader title="Attack library">
        Hand-written attacks by category, plus the ones the AI red team wrote. Mutations are shown
        under the attack they came from.
      </PageHeader>
      <AttackLibrary />
    </>
  );
}
