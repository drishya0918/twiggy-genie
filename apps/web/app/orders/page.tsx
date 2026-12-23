import type { Metadata } from "next";
import { Nav } from "@/components/nav";
import { OrderList } from "./order-list";

export const metadata: Metadata = { title: "Orders" };

export default function OrdersPage() {
  return (
    <>
      <Nav />
      <main className="mx-auto w-full max-w-[90rem] grow px-5 pb-24 pt-6 sm:px-10">
        <h1 className="text-4xl sm:text-5xl">Your orders</h1>
        <OrderList />
      </main>
    </>
  );
}
