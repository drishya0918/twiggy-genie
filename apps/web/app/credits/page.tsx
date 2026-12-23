import type { Metadata } from "next";
import { Nav } from "@/components/nav";
import credits from "@/lib/photo-credits.json";

export const metadata: Metadata = { title: "Photo credits" };

export default function CreditsPage() {
  return (
    <>
      <Nav />
      <main className="mx-auto w-full max-w-3xl grow px-5 pb-24 pt-6 sm:px-10">
        <h1 className="text-4xl sm:text-5xl">Photo credits</h1>
        <p className="mt-3 text-haze">
          Every photo is from Unsplash, used under the Unsplash License and cropped. They show the
          kind of dish, not what a particular restaurant serves.
        </p>
        <ul className="mt-10 divide-y divide-line">
          {credits.map(({ file, dish, photographer, source }) => (
            <li key={file} className="flex justify-between gap-6 py-3">
              {dish}
              <a href={source} className="text-haze underline underline-offset-4 hover:text-cloud">
                {photographer}
              </a>
            </li>
          ))}
        </ul>
      </main>
    </>
  );
}
