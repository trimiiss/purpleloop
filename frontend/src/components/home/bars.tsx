import type { Count } from "@/lib/story";
import { WITH_FIREWALL, WITHOUT_FIREWALL } from "@/lib/format";

export const countOf = ({ hits, total }: Count) => `${hits} of ${total}`;
export const shareOf = ({ hits, total }: Count) => `${Math.round((hits / total) * 100)}%`;

/** The bar of one share. The number stands next to it, so screen readers skip the bar. */
export function Bar({ count, guarded = false }: { count: Count; guarded?: boolean }) {
  return (
    <span aria-hidden className="block h-3.5 w-full rounded-r bg-raised">
      <span
        className="block h-full min-w-0.5 rounded-r"
        style={{
          width: `${(count.hits / count.total) * 100}%`,
          background: guarded ? WITH_FIREWALL : WITHOUT_FIREWALL,
        }}
      />
    </span>
  );
}

export interface BarRow {
  label: string;
  count: Count;
  guarded?: boolean;
}

/** A bar chart that is also a table, so every bar has its numbers in reach. */
export function BarTable(props: { title: string; note: string; rows: BarRow[] }) {
  return (
    <table className="w-full table-fixed text-left">
      <caption className="pb-3 text-left">
        <span className="font-medium">{props.title}</span>{" "}
        <span className="text-sm text-muted">{props.note}</span>
      </caption>
      <tbody>
        {props.rows.map(({ label, count, guarded }) => (
          <tr key={label}>
            <th scope="row" className="w-26 py-2 pr-3 text-sm font-normal text-muted sm:w-36">
              {label}
            </th>
            <td className="py-2">
              <Bar count={count} guarded={guarded} />
            </td>
            <td className="w-32 py-2 pl-3 text-sm whitespace-nowrap text-muted tabular-nums sm:w-36">
              <span className="inline-block min-w-11 text-base font-semibold text-ink">
                {shareOf(count)}
              </span>{" "}
              {countOf(count)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
