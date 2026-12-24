"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";
import { type Eats, EatFields } from "@/components/food-needs";
import { Notice } from "@/components/notice";
import type { ApiError } from "@/lib/api";
import { getInvite, type Invite, joinGroup, list } from "@/lib/group";

export function JoinForm() {
  const { code } = useParams<{ code: string }>();
  const [invite, setInvite] = useState<Invite | null>(null);
  const [problem, setProblem] = useState<ApiError | null>(null);
  const [name, setName] = useState("");
  const [eats, setEats] = useState<Eats>({ diet: "nonveg", allergens: [] });
  const [stage, setStage] = useState<"form" | "sending" | "done">("form");

  useEffect(() => {
    getInvite(code).then(setInvite).catch(setProblem);
  }, [code]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setStage("sending");
    setProblem(null);
    try {
      await joinGroup(code, { name: name.trim(), ...eats });
      setStage("done");
    } catch (error) {
      setProblem(error as ApiError);
      setStage("form");
    }
  }

  if (!invite) {
    return problem ? (
      <>
        <h1 className="mb-6 text-5xl">This table is closed</h1>
        <Notice title={problem.message} detail={problem.hint} />
        <Link href="/" className="btn btn-red mt-8">
          Order for yourself
        </Link>
      </>
    ) : (
      <p className="text-haze" role="status">
        Finding your table…
      </p>
    );
  }

  if (stage === "done") {
    return (
      <div className="rise" role="status">
        <h1 className="text-5xl">You&apos;re in, {name.trim()}.</h1>
        <p className="mt-5 max-w-[45ch] text-lg text-haze">
          Genie will pick you a dish that fits. {invite.host === "A friend" ? "Your friend" : invite.host}{" "}
          places the order. You can close this page.
        </p>
      </div>
    );
  }

  return (
    <form onSubmit={submit} className="space-y-9">
      <div>
        <h1 className="text-5xl sm:text-6xl">
          {invite.host === "A friend" ? "You're invited to eat" : `${invite.host} is ordering food`}
        </h1>
        <p className="mt-4 text-lg text-haze">
          Say what you eat and you&apos;ll get a dish that&apos;s safe for you.
          {invite.names.length > 0 && ` ${list(invite.names)} already joined.`}
        </p>
      </div>
      <label className="block">
        <span className="mb-2 block font-medium">Your first name</span>
        <input
          className="field"
          required
          maxLength={30}
          autoComplete="given-name"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
      </label>
      <EatFields value={eats} onChange={setEats} />
      {problem && <Notice title={problem.message} detail={problem.hint} />}
      <div>
        <button type="submit" className="btn btn-red w-full" disabled={stage === "sending"}>
          Join the table
        </button>
        <p className="mt-4 text-sm text-haze">
          Only the person who invited you sees your answers. They&apos;re deleted once the order is
          placed, or after three hours.
        </p>
      </div>
    </form>
  );
}
