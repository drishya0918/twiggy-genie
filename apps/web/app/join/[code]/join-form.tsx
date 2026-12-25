"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { type FormEvent, useEffect, useState } from "react";
import { type Eats, EatFields } from "@/components/food-needs";
import { Notice } from "@/components/notice";
import type { ApiError } from "@/lib/api";
import { getInvite, getMyShare, type Invite, joinGroup, list, type MyShare } from "@/lib/group";
import { Plate } from "@/components/plate";
import { rupees } from "@/lib/genie";

export function JoinForm() {
  const { code } = useParams<{ code: string }>();
  const [invite, setInvite] = useState<Invite | null>(null);
  const [problem, setProblem] = useState<ApiError | null>(null);
  const [name, setName] = useState("");
  const [eats, setEats] = useState<Eats>({ diet: "nonveg", allergens: [] });
  const [stage, setStage] = useState<"form" | "sending" | "done">("form");
  const [member, setMember] = useState("");

  useEffect(() => {
    getInvite(code).then(setInvite).catch(setProblem);
  }, [code]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setStage("sending");
    setProblem(null);
    try {
      const { member_id } = await joinGroup(code, { name: name.trim(), ...eats });
      setMember(member_id);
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
    const host = invite.host === "A friend" ? "Your friend" : invite.host;
    return <Joined code={code} member={member} name={name.trim()} host={host} />;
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
          Only the person who invited you sees what you eat. It&apos;s deleted once the order is
          placed, or after three hours. Your first name and share stay on their order.
        </p>
      </div>
    </form>
  );
}

/** Stays open on the friend's phone and shows their own plate and share once it's chosen. */
function Joined({
  code,
  member,
  name,
  host,
}: {
  code: string;
  member: string;
  name: string;
  host: string;
}) {
  const [mine, setMine] = useState<MyShare | null>(null);

  useEffect(() => {
    // Once the order is placed the group is gone, and the last share we saw stays on screen.
    const look = () =>
      getMyShare(code, member)
        .then((share) => share.dish && setMine(share))
        .catch(() => undefined);
    const timer = setInterval(look, 5000);
    return () => clearInterval(timer);
  }, [code, member]);

  if (mine?.dish && mine.total_paise !== null) {
    return (
      <div key={mine.dish} className="rise" role="status">
        <Plate name={mine.dish} size={208} />
        <h1 className="mt-8 text-5xl">{mine.dish}</h1>
        <p className="mt-4 text-lg text-haze">
          from {mine.restaurant}. {host} places the order.
        </p>
        <p className="mt-6 text-2xl font-semibold tabular-nums">
          Your share is {rupees(mine.total_paise)}
        </p>
        <p className="mt-1 text-haze">With your part of the fees and taxes.</p>
      </div>
    );
  }
  return (
    <div className="rise" role="status">
      <h1 className="text-5xl">You&apos;re in, {name}.</h1>
      <p className="mt-5 max-w-[45ch] text-lg text-haze">
        Genie will pick you a dish that fits. Keep this page open to see your plate and your share.
      </p>
    </div>
  );
}
