"use client";

import { Check } from "lucide-react";
import { ALLERGENS, CITIES, DIETS, type ProfileForm } from "@/lib/profile";

export type Eats = Pick<ProfileForm, "diet" | "allergens">;

/** Diet and allergies: what a dish has to respect, for the account owner or a guest. */
export function EatFields<T extends Eats>({
  value,
  onChange,
}: {
  value: T;
  onChange: (value: T) => void;
}) {
  const set = (patch: Partial<Eats>) => onChange({ ...value, ...patch });
  return (
    <>
      <fieldset>
        <legend className="mb-3 font-medium">What do you eat?</legend>
        <div className="grid gap-3 sm:grid-cols-2">
          {DIETS.map(({ id, label, detail }) => (
            <label
              key={id}
              className="flex items-center gap-3 rounded-2xl border border-line bg-room px-4 py-3 transition-colors hover:border-haze has-checked:border-cloud has-checked:bg-raised has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-cloud"
            >
              <input
                type="radio"
                name="diet"
                className="size-4 accent-ember"
                checked={value.diet === id}
                onChange={() => set({ diet: id })}
              />
              <span className="leading-snug">
                {label}
                <span className="block text-sm text-haze">{detail}</span>
              </span>
            </label>
          ))}
        </div>
      </fieldset>
      <fieldset>
        <legend className="mb-3 font-medium">Anything you&apos;re allergic to?</legend>
        <div className="flex flex-wrap gap-2.5">
          {Object.entries(ALLERGENS).map(([id, label]) => {
            const on = value.allergens.includes(id);
            return (
              <label
                key={id}
                className="flex min-h-11 items-center gap-2 rounded-full border border-line bg-room px-4 transition-colors hover:border-haze has-checked:border-turmeric has-checked:bg-turmeric has-checked:text-night has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-cloud"
              >
                <input
                  type="checkbox"
                  className="sr-only"
                  checked={on}
                  onChange={() =>
                    set({
                      allergens: on
                        ? value.allergens.filter((a) => a !== id)
                        : [...value.allergens, id],
                    })
                  }
                />
                {on && <Check aria-hidden className="size-4" strokeWidth={3} />}
                {label}
              </label>
            );
          })}
        </div>
      </fieldset>
    </>
  );
}

/** Diet, allergies, budget and address: the limits the server enforces on every dish. */
export function FoodNeeds({
  form,
  onChange,
}: {
  form: ProfileForm;
  onChange: (form: ProfileForm) => void;
}) {
  const set = (patch: Partial<ProfileForm>) => onChange({ ...form, ...patch });
  return (
    <div className="space-y-9">
      <EatFields value={form} onChange={onChange} />
      <div className="grid gap-5 sm:grid-cols-[1fr_1fr]">
        <label>
          <span className="mb-2 block font-medium">City</span>
          <select
            className="field"
            value={form.city}
            onChange={(e) => set({ city: e.target.value })}
          >
            {CITIES.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
        <label>
          <span className="mb-2 block font-medium">
            Usual budget <span className="font-normal text-haze">in ₹, optional</span>
          </span>
          <input
            className="field"
            inputMode="numeric"
            pattern="[0-9]*"
            maxLength={6}
            placeholder="500"
            value={form.budget}
            onChange={(e) => set({ budget: e.target.value.replace(/\D/g, "") })}
          />
        </label>
        <label className="sm:col-span-2">
          <span className="mb-2 block font-medium">Delivery address</span>
          <input
            className="field"
            required
            maxLength={200}
            autoComplete="street-address"
            placeholder="12 MG Road, near the metro"
            value={form.line}
            onChange={(e) => set({ line: e.target.value })}
          />
        </label>
      </div>
    </div>
  );
}
