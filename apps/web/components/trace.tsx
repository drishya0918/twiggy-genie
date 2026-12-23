import { Check, ChevronDown, CircleAlert, LoaderCircle } from "lucide-react";
import type { Step } from "@/lib/genie";
import { describe, details } from "@/lib/steps";

/** What Genie did, one tap away. Shows the latest step while working. */
export function Trace({ steps, done }: { steps: Step[]; done: boolean }) {
  const last = steps.at(-1);
  if (!last) return null;
  const total = steps.reduce((ms, s) => ms + (s.duration_ms ?? 0), 0);
  return (
    <details className="group text-[0.95rem]">
      <summary className="flex min-h-9 w-fit cursor-pointer list-none items-center gap-2 text-haze transition-colors hover:text-cloud [&::-webkit-details-marker]:hidden">
        <Mark step={last} />
        <span aria-live="polite">
          {done
            ? `Checked in ${steps.length} ${steps.length === 1 ? "step" : "steps"}`
            : describe(last)}
        </span>
        <ChevronDown
          aria-hidden
          className="size-4 transition-transform duration-200 group-open:rotate-180"
        />
      </summary>
      <ol className="mt-3 space-y-4 rounded-2xl bg-card px-5 py-4">
        {steps.map((step) => (
          <li key={step.id} className="grid grid-cols-[1.25rem_1fr_auto] gap-x-3">
            <span className="pt-0.5">
              <Mark step={step} />
            </span>
            <div className="min-w-0">
              {describe(step)}
              <dl className="flex flex-wrap gap-x-5 text-sm text-haze">
                {details(step).map(([label, value]) => (
                  <div key={label} className="flex gap-1.5">
                    <dt>{label}</dt>
                    <dd className="break-all text-cloud/85">{value}</dd>
                  </div>
                ))}
              </dl>
              <code className="text-xs text-haze">{step.tool}</code>
            </div>
            <span className="text-sm tabular-nums text-haze">
              {step.duration_ms !== undefined && `${step.duration_ms} ms`}
            </span>
          </li>
        ))}
        {done && <li className="text-sm text-haze">{total} ms in tools</li>}
      </ol>
    </details>
  );
}

function Mark({ step }: { step: Step }) {
  if (step.ok === undefined)
    return <LoaderCircle aria-label="In progress" className="size-4 animate-spin" />;
  return step.ok ? (
    <Check aria-label="Done" className="size-4 text-leaf" strokeWidth={3} />
  ) : (
    <CircleAlert aria-label="Refused" className="size-4 text-turmeric" />
  );
}
