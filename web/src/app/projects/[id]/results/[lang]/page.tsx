import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { ResultsPage } from "@/components/results";
import { isLang } from "@/lib/languages";

export const metadata: Metadata = { title: "Results" };

export default async function Page({ params }: PageProps<"/projects/[id]/results/[lang]">) {
  const { id, lang } = await params;
  if (!isLang(lang)) notFound();
  return <ResultsPage key={lang} id={id} lang={lang} />;
}
