// Where the reader is, as a link: #/heldout/agent@claude-opus-5-6/run1/3.24
// means step 3, call 24 of that run. Without the last part it's the whole run.

export interface Place {
  dataset: string;
  label: string;
  run: number;
  /** [step, call], both counted from 1. */
  at: [number, number] | null;
}

export function readHash(hash = location.hash): Place | null {
  const parts = hash.replace(/^#\/?/, "").split("/").map(decodeURIComponent);
  const run = parts[2]?.match(/^run(\d+)$/);
  if (!run) return null;
  const at = parts[3]?.match(/^(\d+)(?:\.(\d+))?$/);
  return {
    dataset: parts[0],
    label: parts[1],
    run: Number(run[1]),
    at: at ? [Number(at[1]), Number(at[2] ?? 1)] : null,
  };
}

export const writeHash = (place: Place) =>
  `#/${place.dataset}/${place.label}/run${place.run}${place.at ? `/${place.at.join(".")}` : ""}`;
