"use client";

import { ArrowRight } from "lucide-react";
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";
import { Plate } from "@/components/plate";
import { keepAsk } from "@/lib/dishes";
import { useSession } from "@/lib/session";

// Lowest menu prices in the dataset, before fees.
const DISHES = [
  { name: "Mysore Masala Dosa", detail: "Crisp, with a red chilli heart", from: 184 },
  { name: "Paneer Butter Masala", detail: "Soft paneer in a tomato silk", from: 184 },
  { name: "Hyderabadi Chicken Biryani", detail: "Long rice, slow spice", from: 184 },
  { name: "Pav Bhaji", detail: "Buttered buns, big appetite", from: 92 },
];

function useAsk() {
  const router = useRouter();
  const session = useSession();
  return (text: string) => {
    if (text) keepAsk(text);
    router.push(session === "in" || session === "demo" ? "/chat" : "/start");
  };
}

export function CravingForm() {
  const ask = useAsk();
  const [text, setText] = useState("");
  return (
    <form
      onSubmit={(e: FormEvent) => {
        e.preventDefault();
        ask(text.trim());
      }}
      className="mt-9 flex max-w-xl flex-col gap-3 sm:flex-row"
    >
      <input
        aria-label="What are you craving?"
        className="field min-h-14 rounded-full px-6"
        maxLength={300}
        placeholder="Something spicy under ₹300"
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <button type="submit" className="btn btn-red min-h-14 shrink-0 px-9">
        Ask Genie
      </button>
    </form>
  );
}

export function DishRow() {
  const ask = useAsk();
  return (
    <section
      aria-label="Popular cravings"
      className="mx-auto max-w-[90rem] px-5 pt-8 sm:px-10 lg:pt-2"
    >
      <ul className="-mx-5 flex snap-x gap-5 overflow-x-auto px-5 pb-10 pt-24 sm:mx-0 sm:px-0 lg:grid lg:grid-cols-4 lg:gap-7 lg:overflow-visible">
        {DISHES.map(({ name, detail, from }) => (
          <li key={name} className="w-64 shrink-0 snap-center lg:w-auto">
            <button
              type="button"
              onClick={() => ask(`${name}, please`)}
              className="group flex h-full w-full flex-col rounded-[2rem] bg-gradient-to-b from-raised to-room px-6 pb-6 text-left shadow-[0_30px_50px_-30px_#000] transition-transform duration-300 ease-settle hover:-translate-y-1.5"
            >
              <Plate
                name={name}
                size={184}
                className="-mt-22 self-center transition-transform duration-700 ease-settle group-hover:rotate-12"
              />
              <span className="mt-6 text-lg font-medium leading-snug">{name}</span>
              <span className="mb-5 text-[0.95rem] text-haze">{detail}</span>
              <span className="mt-auto flex items-center justify-between">
                <span className="text-rose">from ₹{from}</span>
                <span className="btn-red grid size-11 place-items-center rounded-2xl rounded-br-3xl">
                  <ArrowRight aria-hidden className="size-5" />
                </span>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
