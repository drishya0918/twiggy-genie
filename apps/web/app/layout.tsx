import type { Metadata, Viewport } from "next";
import { Philosopher, Poppins } from "next/font/google";
import "./globals.css";

const philosopher = Philosopher({
  subsets: ["latin"],
  weight: ["400", "700"],
  variable: "--font-philosopher",
});
const poppins = Poppins({
  subsets: ["latin", "devanagari"],
  weight: ["400", "500", "600"],
  variable: "--font-poppins",
});

export const metadata: Metadata = {
  title: { default: "Twiggy: tell Genie what you're craving", template: "%s | Twiggy" },
  description:
    "Order food by chatting. Genie checks every dish against your diet, allergies and budget, and orders only after you say yes.",
};
export const viewport: Viewport = { themeColor: "#0b0b0c", colorScheme: "dark" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${philosopher.variable} ${poppins.variable}`}>
      <body className="flex flex-col">{children}</body>
    </html>
  );
}
