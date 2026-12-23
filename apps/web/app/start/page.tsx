import type { Metadata } from "next";
import { Nav } from "@/components/nav";
import { StartForm } from "./start-form";

export const metadata: Metadata = { title: "Sign in" };

export default function StartPage() {
  return (
    <>
      <Nav />
      <main className="mx-auto w-full max-w-5xl grow px-5 pb-20 pt-6 sm:px-10">
        <StartForm />
      </main>
    </>
  );
}
