import { CircleAlert } from "lucide-react";

export function Notice({ title, detail }: { title: string; detail?: string }) {
  return (
    <p role="alert" className="flex gap-3 rounded-2xl bg-turmeric/12 px-4 py-3 text-[0.95rem]">
      <CircleAlert aria-hidden className="mt-0.5 size-5 shrink-0 text-turmeric" />
      <span>
        {title} {detail && <span className="text-haze">{detail}</span>}
      </span>
    </p>
  );
}
