import { LinkButton } from "@/components/ui";
import page from "@/components/page.module.css";

export default function NotFound() {
  return (
    <div className={page.empty}>
      <h1>This page does not exist</h1>
      <p>The address may be wrong, or the project was deleted.</p>
      <LinkButton href="/">Go to projects</LinkButton>
    </div>
  );
}
