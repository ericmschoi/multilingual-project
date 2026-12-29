import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { EditorPage } from "@/components/editor";
import { isLang } from "@/lib/languages";

export const metadata: Metadata = { title: "Editor" };

export default async function Page({ params }: PageProps<"/projects/[id]/edit/[lang]">) {
  const { id, lang } = await params;
  if (!isLang(lang)) notFound();
  return <EditorPage key={lang} id={id} lang={lang} />;
}
