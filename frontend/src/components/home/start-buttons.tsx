"use client";

import { useEffect } from "react";
import { Button } from "@/components/ui";
import { wakeLab, watchRecording } from "@/lib/api";

export function StartButtons() {
  useEffect(wakeLab, []);
  return (
    <div className="flex flex-wrap gap-3">
      <Button primary className="px-5 py-3 text-base" onClick={() => watchRecording(true, "/arena")}>
        Watch the demo in 5 steps
      </Button>
      <Button className="px-5 py-3 text-base" onClick={() => watchRecording(false, "/arena")}>
        Open the lab
      </Button>
    </div>
  );
}
