const STAGES = [
  { name: "Red team", job: "Hides an order in an email, a file or a ticket." },
  { name: "AI agent", job: "Finds it during normal work, and may obey it." },
  { name: "Firewall", job: "Checks each action before it happens.", main: true },
  { name: "Damage check", job: "Code looks at what left the company." },
  { name: "Learning loop", job: "Writes a new rule and tests it." },
];

/** The way of one attack, and the two ways back that make it a loop. */
export function LoopDiagram() {
  return (
    <div className="mb-12 rounded-xl border border-line bg-surface p-4 sm:p-6">
      {/* Ten columns, so that the ways back can start and end in the middle of a stage. */}
      <ol className="grid gap-y-7 lg:grid-cols-10">
        {STAGES.map(({ name, job, main }) => (
          <li
            key={name}
            className="relative after:absolute after:-bottom-6.5 after:left-1/2 after:-translate-x-1/2 after:text-muted after:content-['↓'] last:after:content-none lg:col-span-2 lg:px-3 lg:after:top-1/2 lg:after:-right-2 lg:after:bottom-auto lg:after:left-auto lg:after:translate-x-0 lg:after:-translate-y-1/2 lg:after:content-['→'] lg:last:after:content-none"
          >
            <div
              className={`h-full rounded-lg border p-3 ${main ? "border-accent bg-accent/10" : "border-line-strong bg-page"}`}
            >
              <p className="font-semibold">{name}</p>
              <p className="mt-1 text-sm text-muted">{job}</p>
            </div>
          </li>
        ))}
      </ol>
      <div className="mt-6 grid gap-4 text-sm lg:mt-2 lg:grid-cols-10 lg:gap-0">
        <WayBack className="lg:col-start-2 lg:col-end-6 lg:mr-4" title="Blocked?">
          The red team reads the reason and rewrites the attack.
        </WayBack>
        <WayBack className="lg:col-start-6 lg:col-end-10 lg:ml-4" title="Got through?">
          A rule that passes its tests joins the firewall.
        </WayBack>
      </div>
    </div>
  );
}

/** On a wide screen: a line from the right end back to an arrow at the left end. */
function WayBack(props: { className: string; title: string; children: string }) {
  return (
    <div className={`relative ${props.className}`}>
      <span aria-hidden className="absolute -top-2 -left-[7px] hidden text-accent lg:block">
        ▲
      </span>
      <div
        aria-hidden
        className="hidden h-7 rounded-b-lg border-x-2 border-b-2 border-accent/60 lg:block"
      />
      <p className="text-muted lg:mt-2 lg:px-4 lg:text-center">
        <span className="font-medium text-ink">{props.title}</span> {props.children}
      </p>
    </div>
  );
}
