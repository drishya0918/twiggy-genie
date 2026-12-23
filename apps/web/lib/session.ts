"use client";

import { useRouter } from "next/navigation";
import { useEffect, useSyncExternalStore } from "react";
import { readSession } from "./api";

function subscribe(notify: () => void) {
  window.addEventListener("storage", notify);
  window.addEventListener("twiggy-session", notify);
  return () => {
    window.removeEventListener("storage", notify);
    window.removeEventListener("twiggy-session", notify);
  };
}

/** "loading" while rendering on the server, then whether someone is signed in. */
export function useSession(): "loading" | "in" | "demo" | "out" {
  return useSyncExternalStore(
    subscribe,
    () => {
      const session = readSession();
      return session ? (session.demo ? "demo" : "in") : "out";
    },
    () => "loading" as const,
  );
}

export function useRequireSession() {
  const session = useSession();
  const router = useRouter();
  useEffect(() => {
    if (session === "out") router.replace("/start");
  }, [session, router]);
  return session === "in" || session === "demo";
}
