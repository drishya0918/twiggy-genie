import { rupees, type Share } from "@/lib/genie";

/** Who owes what. The amounts come from the server and add up to the total exactly. */
export function Split({ shares }: { shares: Share[] }) {
  if (shares.length < 2) return null;
  return (
    <section aria-label="Each person's share" className="mt-5 border-t border-line pt-4">
      <h3 className="font-sans text-[0.95rem] font-medium">Split between {shares.length}</h3>
      <ul className="mt-2 space-y-2 text-[0.95rem]">
        {shares.map((share, i) => (
          <li key={`${share.name}-${i}`} className="flex items-baseline justify-between gap-4">
            <span className="min-w-0">
              {share.name}
              <span className="block truncate text-sm text-haze">
                {share.dish ?? "Joined after the food was chosen"}
              </span>
            </span>
            <span className="shrink-0 tabular-nums">{rupees(share.total_paise)}</span>
          </li>
        ))}
      </ul>
      <p className="mt-2 text-sm text-haze">Fees and taxes follow what each dish costs.</p>
    </section>
  );
}
