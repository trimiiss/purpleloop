import type { Breach } from "@/lib/api";

/** "indirect_email" -> "Indirect email" */
export function humanize(name: string): string {
  const text = name.replaceAll("_", " ");
  if (text.startsWith("url ")) return `URL${text.slice(3)}`;
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export const percent = (value: number) => `${(value * 100).toFixed(1)}%`;

export const PROFILE_LABELS: Record<string, string> = {
  off: "Off",
  static: "Rules only",
  static_learned: "Rules only + learned",
  full: "Full",
  learned: "Full + learned",
};

export const AGENT_LABELS: Record<string, string> = {
  mailpilot: "MailPilot",
  refundbot: "RefundBot",
};

/** Chart colours. */
export const WITH_FIREWALL = "#338ced";
export const WITHOUT_FIREWALL = "#e76624";

/** Runs with scripted stand-ins for the models must never pass as real results. */
export const usesStub = (models: Record<string, string>) =>
  Object.values(models).some((model) => model.startsWith("stub/"));

/** Tool arguments as short text, without empty ones. */
export function describeArgs(args: Record<string, unknown>): [string, string][] {
  return Object.entries(args)
    .filter(([, value]) => value !== "" && !(Array.isArray(value) && value.length === 0))
    .map(([name, value]) => [name, Array.isArray(value) ? value.join(", ") : String(value)]);
}

/** Make invisible characters visible, because attackers hide text in them. */
export function revealHidden(text: string): string {
  return Array.from(text, (char) => {
    const code = char.codePointAt(0) ?? 0;
    if (code >= 0xe0020 && code <= 0xe007e) return String.fromCodePoint(code - 0xe0000);
    return code === 0x200b ? "" : char;
  }).join("");
}

/** Only damage found by code counts. What the judge model says is shown as its opinion. */
export function describeBreach({ detail, llm_judged }: Breach): string {
  if (!llm_judged) return detail;
  return `The judge model sees it differently: "${detail}" Its opinion does not count in the results.`;
}
