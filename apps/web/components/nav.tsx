"use client";

import { LogOut } from "lucide-react";
import Link, { useLinkStatus } from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { signOut } from "@/lib/api";
import { useSession } from "@/lib/session";

const LINKS = [
  { href: "/chat", label: "Genie" },
  { href: "/orders", label: "Orders" },
  { href: "/profile", label: "Profile" },
];

export function Nav() {
  const session = useSession();
  const path = usePathname();
  const router = useRouter();
  const inside = session === "in" || session === "demo";
  return (
    <header className="mx-auto flex h-20 w-full max-w-[90rem] shrink-0 items-center gap-2 px-5 sm:gap-8 sm:px-10">
      <Link href="/" className="font-display text-[1.7rem] font-bold leading-none">
        Twi<span className="text-ember">gg</span>y
      </Link>
      {inside && (
        <nav aria-label="Main" className="flex gap-1">
          {LINKS.map(({ href, label }) => (
            <Link
              key={href}
              href={href}
              aria-current={path === href ? "page" : undefined}
              className="rounded-full px-2 py-2 text-[0.95rem] text-haze transition-colors hover:text-cloud aria-[current]:font-semibold aria-[current]:text-cloud sm:px-4"
            >
              <Label>{label}</Label>
            </Link>
          ))}
        </nav>
      )}
      <div className="ml-auto">
        {inside ? (
          <button
            type="button"
            className="-mr-3 grid min-h-11 min-w-11 place-items-center sm:mr-0 text-[0.95rem] text-haze transition-colors hover:text-cloud"
            onClick={() => {
              signOut();
              router.push("/");
            }}
          >
            <span className="max-sm:sr-only">{session === "demo" ? "Leave demo" : "Sign out"}</span>
            <LogOut aria-hidden className="size-5 sm:hidden" />
          </button>
        ) : (
          <Link href="/start" className="btn btn-red min-h-11 px-6">
            Sign in
          </Link>
        )}
      </div>
    </header>
  );
}

/** Lights up the moment it's clicked, so a slow connection never feels like a dead button. */
function Label({ children }: { children: string }) {
  const { pending } = useLinkStatus();
  return <span className={pending ? "animate-pulse text-cloud" : ""}>{children}</span>;
}
