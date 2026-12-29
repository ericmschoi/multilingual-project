"use client";

import Link from "next/link";
import { useProfiles, useProjects } from "@/api/hooks";
import type { Project } from "@/api/types";
import { dateTime, duration } from "@/lib/format";
import { LANGUAGES } from "@/lib/languages";
import { describeProblem } from "@/lib/problems";
import { languageStatus, projectStatus } from "@/lib/status";
import { LinkButton, Loading, Problem, Status } from "./ui";
import page from "./page.module.css";
import styles from "./project-list.module.css";

export function ProjectList() {
  const { data, error, mutate } = useProjects();
  return (
    <>
      <div className={page.head}>
        <h1>Projects</h1>
        {data && data.length > 0 && (
          <LinkButton href="/new" look="primary">
            New dub
          </LinkButton>
        )}
      </div>
      {data ? (
        data.length ? (
          <ul className={page.rows}>
            {data.map((p) => (
              <Row key={p.id} project={p} />
            ))}
          </ul>
        ) : (
          <Empty />
        )
      ) : error ? (
        <Problem error={error} retry={() => mutate()} />
      ) : (
        <Loading label="Loading projects" />
      )}
    </>
  );
}

function Row({ project }: { project: Project }) {
  const status = projectStatus(project);
  return (
    <li className={styles.row}>
      <div>
        <Link href={`/projects/${project.id}`} className={styles.name}>
          {project.name}
        </Link>
        <p className="quiet small number">
          {dateTime(project.created_at)}
          {project.duration ? ` · ${duration(project.duration)}` : ""}
          {project.has_video ? " · video" : ""}
        </p>
        {project.status !== "ready" && (
          <Status tone={status.tone}>{project.error ? describeProblem(project.error).title : status.text}</Status>
        )}
      </div>
      <ul className={styles.languages} aria-label={`Languages of ${project.name}`}>
        {project.languages.map((l) => {
          const state = languageStatus(l);
          const content = (
            <>
              {LANGUAGES[l.lang].name}
              <Status tone={state.tone}>{state.text}</Status>
            </>
          );
          return (
            <li key={l.lang}>
              {l.status === "ready" ? (
                <Link className={styles.language} href={`/projects/${project.id}/edit/${l.lang}`}>
                  {content}
                </Link>
              ) : (
                <span className={styles.language}>{content}</span>
              )}
            </li>
          );
        })}
      </ul>
    </li>
  );
}

function Empty() {
  const { data } = useProfiles();
  const hasVoice = data?.some((p) => p.status === "ready");
  return (
    <div className={page.empty}>
      <h2>No projects yet</h2>
      {hasVoice ? (
        <>
          <p>Choose a Korean recording and the languages you want. Your dubs appear here.</p>
          <LinkButton href="/new" look="primary">
            New dub
          </LinkButton>
        </>
      ) : (
        <>
          <p>First, record your voice. Then you can dub Korean recordings of yourself.</p>
          <LinkButton href="/voices" look="primary">
            Set up your voice
          </LinkButton>
        </>
      )}
    </div>
  );
}
