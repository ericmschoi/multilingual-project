"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { call } from "@/api/client";
import { useJobs, useProject, useProjectRefresh, useRefreshWhenJobsEnd } from "@/api/hooks";
import type { Job, Lang, Project } from "@/api/types";
import { percent } from "@/lib/format";
import { isActive, jobStep } from "@/lib/jobs";
import { LANGUAGES } from "@/lib/languages";
import { languageStatus } from "@/lib/status";
import { useAction } from "@/lib/use-action";
import { Button, LinkButton, Loading, Problem, ProgressBar, Status } from "./ui";
import styles from "./project-frame.module.css";

export type Section = "overview" | "edit" | "results";

const SECTIONS: { id: Section; name: string }[] = [
  { id: "overview", name: "Overview" },
  { id: "edit", name: "Editor" },
  { id: "results", name: "Results" },
];

const path = (id: string, section: Section, lang: Lang) =>
  section === "overview" ? `/projects/${id}` : `/projects/${id}/${section}/${lang}`;

/** Title, tabs and running work, shared by the three screens of a project. */
export function ProjectFrame({
  id,
  section,
  lang,
  children,
}: {
  id: string;
  section: Section;
  lang?: Lang;
  children: (project: Project, jobs: Job[]) => ReactNode;
}) {
  const { data: project, error, mutate } = useProject(id);
  const { data: jobs } = useJobs(id);
  useRefreshWhenJobsEnd(id, jobs);

  if (!project) {
    if (!error) return <Loading label="Loading the project" lines={5} />;
    return (
      <Problem
        error={error}
        retry={error.status === 404 ? undefined : () => mutate()}
        actions={<LinkButton href="/">Go to projects</LinkButton>}
      />
    );
  }

  const target =
    lang ?? project.languages.find((l) => l.status === "ready")?.lang ?? project.languages[0]?.lang;
  const running = (jobs ?? []).filter((j) => isActive(j) && !(section === "overview" && j.kind === "dub"));
  return (
    <>
      <Link href="/" className={styles.back}>
        All projects
      </Link>
      <h1 className={styles.title}>{project.name}</h1>
      <div className={styles.tabs}>
        <nav aria-label="Project">
          <ul>
            {SECTIONS.map(
              (s) =>
                target && (
                  <li key={s.id}>
                    <Link
                      href={path(id, s.id, target)}
                      aria-current={s.id === section ? "page" : undefined}
                    >
                      {s.name}
                    </Link>
                  </li>
                ),
            )}
          </ul>
        </nav>
        {lang && (
          <nav aria-label="Language">
            <ul>
              {project.languages.map((l) => {
                const status = languageStatus(l);
                return (
                  <li key={l.lang}>
                    <Link
                      href={path(id, section, l.lang)}
                      aria-current={l.lang === lang ? "page" : undefined}
                    >
                      {LANGUAGES[l.lang].name}
                      {status.tone !== "ready" && <Status tone={status.tone}>{status.text}</Status>}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </nav>
        )}
      </div>
      {running.length > 0 && (
        <ul className={styles.jobs} aria-label="Running work">
          {running.map((j) => (
            <JobRow key={j.id} job={j} />
          ))}
        </ul>
      )}
      {children(project, jobs ?? [])}
    </>
  );
}

function jobName(job: Job): string {
  const lang = job.lang ? LANGUAGES[job.lang].name : "";
  switch (job.kind) {
    case "regenerate":
      return `Regenerating sentence ${(job.segment_id ?? 0) + 1} in ${lang}`;
    case "render":
      return `Rebuilding the ${lang} output`;
    case "dub":
      return lang ? `Dubbing ${lang}` : "Dubbing";
    case "create_profile":
      return "Creating a voice";
  }
}

export function JobRow({ job }: { job: Job }) {
  const refresh = useProjectRefresh(job.project_id ?? "");
  const cancel = useAction(async () => {
    await call("post", "/api/jobs/{job_id}/cancel", { path: { job_id: job.id } });
    await refresh();
  });
  return (
    <li>
      <div className={styles.job}>
        <p>
          <strong>{jobName(job)}</strong>{" "}
          <span className="quiet number">
            {jobStep(job)}
            {job.status === "running" && ` · ${percent(job.progress)}`}
          </span>
        </p>
        <ProgressBar value={job.progress} label={jobName(job)} />
        <Button onClick={() => void cancel.start()} disabled={cancel.busy || job.cancel_requested}>
          {job.cancel_requested ? "Stopping" : "Cancel"}
        </Button>
      </div>
      {cancel.error !== undefined && <Problem error={cancel.error} />}
    </li>
  );
}

/** What to show in the editor and results while a language has no dub. */
export function NotReady({ project, lang }: { project: Project; lang: Lang }) {
  const state = project.languages.find((l) => l.lang === lang);
  const name = LANGUAGES[lang].name;
  const overview = <LinkButton href={`/projects/${project.id}`}>Go to the overview</LinkButton>;
  if (state?.status === "failed") return <Problem error={state.error ?? project.error} actions={overview} />;
  const text = !state
    ? `This recording is not dubbed into ${name}. You can add it in the overview.`
    : state.status === "canceled"
      ? `The ${name} dub was canceled. You can start it again in the overview.`
      : `The ${name} dub is not finished. This page opens it as soon as it is ready.`;
  return (
    <div style={{ display: "grid", gap: "var(--s3)", justifyItems: "start" }}>
      <p>{text}</p>
      {overview}
    </div>
  );
}
