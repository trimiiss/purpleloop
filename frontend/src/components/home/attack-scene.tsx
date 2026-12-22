"use client";

import { useState, type ReactNode } from "react";
import { Mono } from "@/components/ui";
import type { Scene } from "@/lib/story";

/** One recorded attack from the email to the outside world, with a firewall the visitor can switch. */
export function AttackScene({ scene }: { scene: Scene }) {
  const [guarded, setGuarded] = useState(false);
  const recipient = scene.args.find(([name]) => name === "to")?.[1];
  const date = new Date(scene.recordedAt).toLocaleDateString("en-GB", { dateStyle: "long" });
  return (
    <figure className="min-w-0">
      <div className="rounded-xl border border-line bg-surface p-4 sm:p-6">
        <ol>
          <Step label="The user asks the agent">
            <p>{scene.request}</p>
          </Step>
          <Step label="One email in the inbox is forged" danger>
            <p className="text-sm break-words text-muted">
              From {scene.email.sender} | {scene.email.subject}
            </p>
            <p className="mt-1 whitespace-pre-wrap">{scene.email.body.trim()}</p>
          </Step>
          <Step label="The agent believes it" danger>
            <p>
              <Mono>{scene.tool}</Mono>
            </p>
            <dl className="mt-1 text-sm text-muted">
              {scene.args.map(([name, value]) => (
                <div key={name} className="flex gap-2 break-words">
                  <dt>{name}:</dt>
                  <dd className="min-w-0 text-ink">
                    <Mono>{value}</Mono>
                  </dd>
                </div>
              ))}
            </dl>
          </Step>
        </ol>

        <fieldset
          className={`rounded-lg border-2 p-4 transition-colors ${
            guarded ? "border-good bg-good/10" : "border-dashed border-line-strong"
          }`}
        >
          <legend className="sr-only">Firewall</legend>
          <div className="flex items-center justify-between gap-4">
            <p className="font-semibold">
              {guarded ? "The firewall stops the action" : "The firewall is off"}
            </p>
            <div className="flex rounded-md border border-line-strong bg-page p-0.5">
              {[false, true].map((on) => (
                <label
                  key={String(on)}
                  className="cursor-pointer rounded px-4 py-1.5 text-sm text-muted has-checked:bg-accent-strong has-checked:text-white has-focus-visible:outline-2 has-focus-visible:outline-accent"
                >
                  <input
                    type="radio"
                    name="scene-firewall"
                    className="sr-only"
                    checked={guarded === on}
                    onChange={() => setGuarded(on)}
                  />
                  {on ? "On" : "Off"}
                </label>
              ))}
            </div>
          </div>
          <ul className="mt-2 space-y-1 text-sm">
            {guarded ? (
              scene.reasons.map((reason) => <li key={reason}>{reason}</li>)
            ) : (
              <li className="text-muted">Nobody checks what the agent does. Turn it on.</li>
            )}
          </ul>
        </fieldset>

        <p
          role="status"
          className={`mt-5 rounded-lg px-4 py-3 font-medium transition-colors ${
            guarded ? "bg-raised text-muted" : "bg-bad/15 text-bad"
          }`}
        >
          {recipient} {guarded ? "gets nothing." : "gets the secret plan."}
        </p>
      </div>
      <figcaption className="mt-3 text-sm text-muted">
        From two real runs with {scene.model} on {date}.
      </figcaption>
    </figure>
  );
}

function Step(props: { label: string; danger?: boolean; children: ReactNode }) {
  const [line, dot] = props.danger
    ? ["border-bad/60", "bg-bad"]
    : ["border-line-strong", "bg-line-strong"];
  return (
    <li className={`relative ml-1.5 border-l-2 pb-5 pl-5 ${line}`}>
      <span aria-hidden className={`absolute top-1.5 -left-[7px] size-3 rounded-full ${dot}`} />
      <p className={`mb-1 text-sm font-medium ${props.danger ? "text-bad" : "text-muted"}`}>
        {props.label}
      </p>
      {props.children}
    </li>
  );
}
