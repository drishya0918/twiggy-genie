"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";
import { FoodNeeds } from "@/components/food-needs";
import { Notice } from "@/components/notice";
import { ApiError, logIn, signUp, tryDemo } from "@/lib/api";
import { getProfile, type ProfileForm, saveProfile, toForm } from "@/lib/profile";

const DEMOS = [
  {
    title: "Vegetarian, no peanuts",
    detail: "Bengaluru, ₹500 budget",
    profile: { diet: "veg", allergens: ["peanut"], city: "Bengaluru", budget: 500 },
  },
  {
    title: "Jain, no gluten",
    detail: "Mumbai, ₹600 budget",
    profile: { diet: "jain", allergens: ["gluten"], city: "Mumbai", budget: 600 },
  },
  {
    title: "Eats everything but shellfish",
    detail: "Chennai, ₹900 budget",
    profile: { diet: "nonveg", allergens: ["shellfish"], city: "Chennai", budget: 900 },
  },
];

export function StartForm() {
  const router = useRouter();
  const [step, setStep] = useState<"login" | "signup" | "needs">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [needs, setNeeds] = useState<ProfileForm>(toForm());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  async function run(work: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await work();
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, "UNKNOWN", "Something went wrong."));
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void run(async () => {
      if (step === "signup") {
        await signUp(email, password, name);
        setStep("needs");
        return;
      }
      if (step === "login") {
        await logIn(email, password);
        // Someone who left before giving an address still needs one to order.
        const profile = await getProfile();
        if (!profile.default_address) {
          setNeeds(toForm(profile));
          setStep("needs");
          return;
        }
      } else {
        await saveProfile(needs);
      }
      router.push("/chat");
    });
  }

  if (step === "needs") {
    return (
      <form onSubmit={submit} className="rise mx-auto max-w-2xl space-y-9">
        <div>
          <h1 className="text-4xl sm:text-5xl">Set your table</h1>
          <p className="mt-3 text-haze">
            Genie never suggests a dish that breaks these, and the kitchen check can&apos;t be
            talked round.
          </p>
        </div>
        <FoodNeeds form={needs} onChange={setNeeds} />
        {error && <Notice title={error.message} detail={error.hint} />}
        <button type="submit" className="btn btn-red w-full sm:w-auto" disabled={busy}>
          {busy ? "Saving…" : "Meet Genie"}
        </button>
      </form>
    );
  }

  const creating = step === "signup";
  return (
    <div className="grid gap-14 md:grid-cols-[1fr_1fr] md:gap-20">
      <form onSubmit={submit} className="space-y-6">
        <h1 className="text-4xl sm:text-5xl">{creating ? "Pull up a chair" : "Welcome back"}</h1>
        {creating && (
          <label className="block">
            <span className="mb-2 block font-medium">
              Name <span className="font-normal text-haze">optional</span>
            </span>
            <input
              className="field"
              autoComplete="given-name"
              maxLength={80}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </label>
        )}
        <label className="block">
          <span className="mb-2 block font-medium">Email</span>
          <input
            className="field"
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </label>
        <label className="block">
          <span className="mb-2 block font-medium">Password</span>
          <input
            className="field"
            type="password"
            required
            minLength={creating ? 10 : 1}
            autoComplete={creating ? "new-password" : "current-password"}
            aria-describedby={creating ? "password-help" : undefined}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          {creating && (
            <span id="password-help" className="mt-2 block text-sm text-haze">
              At least 10 characters.
            </span>
          )}
        </label>
        {error && <Notice title={error.message} detail={error.hint} />}
        <button type="submit" className="btn btn-red w-full" disabled={busy}>
          {busy ? "One moment…" : creating ? "Create account" : "Sign in"}
        </button>
        <p className="text-haze">
          {creating ? "Already have an account?" : "New here?"}{" "}
          <button
            type="button"
            className="py-1 text-cloud underline decoration-ember decoration-2 underline-offset-4"
            onClick={() => {
              setStep(creating ? "login" : "signup");
              setError(null);
            }}
          >
            {creating ? "Sign in" : "Create an account"}
          </button>
        </p>
      </form>
      <section aria-labelledby="demo" className="md:pt-3">
        <h2 id="demo" className="text-3xl">
          Just looking?
        </h2>
        <p className="mt-3 text-haze">
          Borrow a table for a while. No email needed, and restaurants take demo orders at any hour.
        </p>
        <ul className="mt-6 divide-y divide-line border-y border-line">
          {DEMOS.map(({ title, detail, profile }) => (
            <li key={title}>
              <button
                type="button"
                disabled={busy}
                className="group flex w-full items-center justify-between gap-4 py-5 text-left transition-colors hover:text-rose disabled:opacity-55"
                onClick={() =>
                  void run(async () => {
                    await tryDemo(profile);
                    router.push("/chat");
                  })
                }
              >
                <span className="font-medium">
                  {title}
                  <span className="block text-[0.95rem] font-normal text-haze">{detail}</span>
                </span>
                <span className="text-rose">Sit here</span>
              </button>
            </li>
          ))}
        </ul>
        <p className="mt-6 text-sm text-haze">
          Twiggy is a demonstration. No money changes hands and no food is delivered.
        </p>
      </section>
    </div>
  );
}
