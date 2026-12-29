"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { SWRConfig } from "swr";
import type { ReactNode } from "react";
import { useHealth } from "@/api/hooks";
import { isUnreachable } from "@/lib/problems";
import { ThemeButton } from "./theme";
import { Notice } from "./ui";
import styles from "./shell.module.css";

const PAGES = [
  { href: "/", name: "Projects", match: /^\/($|projects)/ },
  { href: "/new", name: "New dub", match: /^\/new/ },
  { href: "/voices", name: "Voices", match: /^\/voices/ },
];

/** One message for the whole app when the service is down or cannot read audio. */
function Connection() {
  const { data, error } = useHealth();
  if (isUnreachable(error)) {
    return (
      <div className={styles.connection}>
        <Notice tone="warn" title="The dubbing service is not running">
          <p>
            Start it with “make dev” in the project folder. This page reconnects by itself, and
            text you typed stays here.
          </p>
        </Notice>
      </div>
    );
  }
  if (data && !data.ffmpeg) {
    return (
      <div className={styles.connection}>
        <Notice tone="error" title="ffmpeg is missing, so no recording can be read">
          <p>Install it with “brew install ffmpeg”, then restart the service.</p>
        </Notice>
      </div>
    );
  }
  return null;
}

export function Shell({ children }: { children: ReactNode }) {
  const path = usePathname();
  return (
    <SWRConfig value={{ dedupingInterval: 500 }}>
      <a className={styles.skip} href="#main">
        Skip to content
      </a>
      <header className={styles.top}>
        <div className={styles.bar}>
          <Link href="/" className={styles.home}>
            Voice dubbing
          </Link>
          <nav className={styles.nav} aria-label="Main">
            {PAGES.map((p) => (
              <Link key={p.href} href={p.href} aria-current={p.match.test(path) ? "page" : undefined}>
                {p.name}
              </Link>
            ))}
          </nav>
          <ThemeButton />
        </div>
      </header>
      <Connection />
      <main id="main" className={styles.main} tabIndex={-1}>
        {children}
      </main>
    </SWRConfig>
  );
}
