"use client";

import { useEffect, useState } from "react";
import { Button } from "@/components/ui";
import { API_URL, choseRecording, waitForLab, watchRecording } from "@/lib/api";
import { usesStub } from "@/lib/format";
import { useDemo } from "@/lib/use-api";

const LAB_NOTES = {
  starting: "The live lab is starting, which can take a minute. ",
  ready: "The live lab is ready now. ",
  down: "The live lab cannot be reached right now. ",
};

/** Says on every page that this is a recording, and what kind of models it was made with. */
export function DemoBanner() {
  const demo = useDemo();
  const [lab, setLab] = useState<keyof typeof LAB_NOTES>("starting");
  // The recording plays because the lab did not answer, and not because the visitor chose it.
  const waiting = Boolean(demo) && Boolean(API_URL) && !choseRecording();

  useEffect(() => {
    if (waiting) void waitForLab().then((up) => setLab(up ? "ready" : "down"));
  }, [waiting]);

  if (!demo) return null;
  const date = new Date(demo.recordedAt).toLocaleDateString("en-GB", { dateStyle: "long" });
  const ready = waiting && lab === "ready";
  return (
    <div role="status" className="border-b border-warn/40 bg-warn/10 text-sm text-warn">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2">
        <p className="min-w-0 flex-1 basis-72">
          <strong>Recorded demo.</strong> {waiting && LAB_NOTES[lab]}
          {usesStub(demo.models)
            ? `Every step was recorded from the real system on ${date}, but with scripted stand-ins for the AI models. It shows how Inoculate works, not how well.`
            : `Every step was recorded from the real system on ${date}. The agent's model was ${demo.models.target}.`}
        </p>
        <Button
          className="px-2 py-1 text-ink"
          onClick={() => {
            demo.reset();
            location.reload();
          }}
        >
          Start over
        </Button>
        {API_URL && (
          <Button
            primary={ready}
            className={ready ? "px-2 py-1" : "px-2 py-1 text-ink"}
            onClick={() => watchRecording(false)}
          >
            Try the live lab
          </Button>
        )}
      </div>
    </div>
  );
}
