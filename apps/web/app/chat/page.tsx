import type { Metadata } from "next";
import { Room } from "./room";

export const metadata: Metadata = { title: "Genie" };

export default function ChatPage() {
  return <Room />;
}
