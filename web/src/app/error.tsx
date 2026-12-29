"use client";

import { Button, Notice } from "@/components/ui";

export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <Notice tone="error" title="This page stopped working" actions={<Button onClick={reset}>Load it again</Button>}>
      <p>Your projects are safe. If it happens again, reload the browser tab.</p>
    </Notice>
  );
}
