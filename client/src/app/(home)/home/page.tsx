import type { Metadata } from "next";
import Office from "@/modules/office/Office";

export const metadata: Metadata = { title: "Home" };

export default function HomePage() {
  return <Office />;
}
