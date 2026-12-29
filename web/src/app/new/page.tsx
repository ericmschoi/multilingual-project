import type { Metadata } from "next";
import { NewDub } from "@/components/new-dub";

export const metadata: Metadata = { title: "New dub" };

export default function Page() {
  return <NewDub />;
}
