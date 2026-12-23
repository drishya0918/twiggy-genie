"use client";

import { Check } from "lucide-react";
import { type FormEvent, useEffect, useState } from "react";
import { FoodNeeds } from "@/components/food-needs";
import { Notice } from "@/components/notice";
import { ApiError } from "@/lib/api";
import { getProfile, type Profile, type ProfileForm, saveProfile, toForm } from "@/lib/profile";
import { useRequireSession } from "@/lib/session";

export function ProfileEditor() {
  const ready = useRequireSession();
  const [profile, setProfile] = useState<Profile>();
  const [form, setForm] = useState<ProfileForm>();
  const [state, setState] = useState<"idle" | "saving" | "saved">("idle");
  const [error, setError] = useState<ApiError | null>(null);

  useEffect(() => {
    if (!ready) return;
    getProfile()
      .then((p) => {
        setProfile(p);
        setForm(toForm(p));
      })
      .catch(setError);
  }, [ready]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!form) return;
    setState("saving");
    setError(null);
    try {
      const next = await saveProfile(form, profile);
      setProfile(next);
      setForm(toForm(next));
      setState("saved");
    } catch (e) {
      setError(e as ApiError);
      setState("idle");
    }
  }

  if (!form) {
    return error ? (
      <Notice title={error.message} detail={error.hint} />
    ) : (
      <div aria-busy="true" aria-label="Loading your profile" className="space-y-4">
        {[0, 1, 2].map((i) => (
          <div key={i} className="h-24 animate-pulse rounded-2xl bg-card" />
        ))}
      </div>
    );
  }
  return (
    <form onSubmit={submit} className="space-y-9">
      <FoodNeeds
        form={form}
        onChange={(next) => {
          setForm(next);
          setState("idle");
        }}
      />
      {error && <Notice title={error.message} detail={error.hint} />}
      <div className="flex flex-wrap items-center gap-5">
        <button type="submit" className="btn btn-red" disabled={state === "saving"}>
          {state === "saving" ? "Saving…" : "Save changes"}
        </button>
        <p role="status" className="flex items-center gap-2 text-leaf">
          {state === "saved" && (
            <>
              <Check aria-hidden className="size-5" /> Saved
            </>
          )}
        </p>
      </div>
    </form>
  );
}
