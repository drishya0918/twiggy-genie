import Image from "next/image";
import Link from "next/link";
import { Nav } from "@/components/nav";
import { CravingForm, DishRow } from "./cravings";

export default function Home() {
  return (
    <>
      <div className="relative overflow-hidden">
        <Nav />
        <main>
          <section className="mx-auto grid max-w-[90rem] items-center px-5 sm:px-10 lg:min-h-[36rem] lg:grid-cols-[1fr_1.05fr]">
            <div className="relative z-10 pb-4 pt-8 lg:py-10">
              <h1 className="text-[clamp(2.9rem,6.2vw,5.4rem)] leading-[1.02]">
                Crave it.
                <br />
                Say it.
                <br />
                It’s dinner.
              </h1>
              <p className="mt-6 max-w-[42ch] text-lg text-haze">
                Tell Genie what you want, what you can&apos;t eat and what you&apos;ll spend. It
                checks every dish, and orders only when you say yes.
              </p>
              <CravingForm />
            </div>
            {/* The photo's own black background melts into the page. */}
            <div className="relative -mx-5 -mt-6 aspect-square max-h-[26rem] w-[calc(100%+2.5rem)] sm:max-h-none lg:mx-0 lg:mt-0 lg:-mr-24 lg:w-[calc(100%+6rem)]">
              <Image
                src="/hero.webp"
                alt="A steel thali with rice, naan, papad and small bowls of curry, with chillies and coriander scattered around it"
                fill
                priority
                sizes="(min-width: 1024px) 55vw, 100vw"
                className="hero-plate object-contain"
              />
            </div>
          </section>
          <DishRow />
          <section className="mx-auto grid max-w-[90rem] gap-x-20 gap-y-12 px-5 py-24 sm:px-10 lg:grid-cols-[0.9fr_1.1fr]">
            <h2 className="text-4xl sm:text-5xl">It can’t be sweet-talked into the wrong dish.</h2>
            <div className="max-w-[60ch] space-y-6 text-lg text-haze">
              <p>
                <span className="text-cloud">
                  Your limits are checked by code, not by the chat.
                </span>{" "}
                Diet and allergies are tested when Genie searches, again when a dish goes in the
                cart, and once more when you order.
              </p>
              <p>
                <span className="text-cloud">Under ₹300 means ₹300 at your door.</span> Packaging,
                delivery and GST are counted before anything is suggested.
              </p>
              <p>
                <span className="text-cloud">Your yes works once.</span> It covers the exact plate,
                total and address on screen, for five minutes. Change anything and Genie asks again.
              </p>
            </div>
          </section>
        </main>
      </div>
      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-[90rem] flex-wrap justify-between gap-x-10 gap-y-3 px-5 py-8 text-sm text-haze sm:px-10">
          <p className="max-w-[70ch]">
            Twiggy is a demonstration: no money changes hands and no food is delivered. Photos are
            serving suggestions, not the restaurants&apos; own dishes.
          </p>
          <Link href="/credits" className="underline underline-offset-4 hover:text-cloud">
            Photo credits
          </Link>
        </div>
      </footer>
    </>
  );
}
