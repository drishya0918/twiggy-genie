import type { Metadata } from "next";
import { Nav } from "@/components/nav";
import { ProfileEditor } from "./profile-editor";

export const metadata: Metadata = { title: "Profile" };

export default function ProfilePage() {
  return (
    <>
      <Nav />
      <main className="mx-auto w-full max-w-2xl grow px-5 pb-24 pt-6 sm:px-10">
        <h1 className="text-4xl sm:text-5xl">What Genie must respect</h1>
        <p className="mb-10 mt-3 text-haze">
          Changes apply at once, including to dishes already in your cart.
        </p>
        <ProfileEditor />
      </main>
    </>
  );
}
