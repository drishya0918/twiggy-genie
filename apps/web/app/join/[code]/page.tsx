import type { Metadata } from "next";
import { Nav } from "@/components/nav";
import { JoinForm } from "./join-form";

// The link is the key to the table, so keep it out of search engines and referrers.
export const metadata: Metadata = {
  title: "Join the table",
  robots: { index: false },
  referrer: "no-referrer",
};

export default function JoinPage() {
  return (
    <>
      <Nav />
      <main className="mx-auto w-full max-w-2xl grow px-5 pb-20 pt-6 sm:px-10">
        <JoinForm />
      </main>
    </>
  );
}
