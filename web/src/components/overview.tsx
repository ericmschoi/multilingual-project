"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { call } from "@/api/client";
import { useProfiles, useProjectRefresh } from "@/api/hooks";
import type { Lang, LanguageState, Project } from "@/api/types";
import { dateTime, duration } from "@/lib/format";
import { isActive } from "@/lib/jobs";
import { LANGS, LANGUAGES } from "@/lib/languages";
import { languageStatus } from "@/lib/status";
import { useAction } from "@/lib/use-action";
import { JobRow, ProjectFrame } from "./project-frame";
import { Actions, Button, ConfirmDelete, LinkButton, Problem, ProgressBar, Status } from "./ui";
import page from "./page.module.css";
import styles from "./overview.module.css";

export function Overview({ id }: { id: string }) {
  return (
    <ProjectFrame id={id} section="overview">
      {(project) => <Content project={project} />}
    </ProjectFrame>
  );
}

/** Failures of the recording itself. Dubbing it again gives the same result. */
const NEEDS_OTHER_FILE = new Set(["voice_mismatch", "no_speech", "bad_audio", "too_long"]);

function Content({ project }: { project: Project }) {
  const refresh = useProjectRefresh(project.id);
  const dub = useAction(async (languages: Lang[]) => {
    await call("post", "/api/projects/{project_id}/dub", {
      path: { project_id: project.id },
      body: { languages },
    });
    await refresh();
  });
  const active = isActive(project.job);
  const otherFile = project.error && NEEDS_OTHER_FILE.has(project.error.code);
  const unfinished = project.languages.filter((l) => l.status === "failed" || l.status === "canceled");
  const missing = LANGS.filter((l) => !project.languages.some((x) => x.lang === l));
  const canStart = !active && !dub.busy && !otherFile && project.profile_id !== null;
  // A failure of the whole recording is shown once, not for every language.
  const shared = project.error && unfinished.length === project.languages.length;

  return (
    <div className={page.stack}>
      {active && project.job && (
        <ul>
          <JobRow job={project.job} />
        </ul>
      )}
      {project.error && shared && (
        <Problem
          error={project.error}
          actions={
            otherFile ? (
              <LinkButton
                look="primary"
                href={project.profile_id ? `/new?voice=${project.profile_id}` : "/new"}
              >
                Choose another recording
              </LinkButton>
            ) : (
              canStart && (
                <Button look="primary" onClick={() => void dub.start(unfinished.map((l) => l.lang))}>
                  Try again
                </Button>
              )
            )
          }
        />
      )}
      {dub.error !== undefined && <Problem error={dub.error} />}

      <section className={page.tight} aria-labelledby="languages">
        <h2 id="languages">Languages</h2>
        <ul className={page.rows}>
          {project.languages.map((l) => (
            <Language
              key={l.lang}
              project={project}
              state={l}
              showError={!shared}
              retry={canStart ? () => void dub.start([l.lang]) : undefined}
            />
          ))}
        </ul>
      </section>

      {missing.length > 0 && !otherFile && (
        <section className={page.tight} aria-labelledby="add">
          <h2 id="add">Add a language</h2>
          {project.profile_id === null ? (
            <p className="quiet">The voice of this project was deleted, so nothing new can be dubbed.</p>
          ) : (
            <>
              {active && <p className="quiet">You can add languages when the current dub is finished.</p>}
              <Actions>
                {missing.map((l) => (
                  <Button key={l} disabled={!canStart} onClick={() => void dub.start([l])}>
                    Add {LANGUAGES[l].name}
                  </Button>
                ))}
              </Actions>
            </>
          )}
        </section>
      )}
      <Details project={project} />
    </div>
  );
}

function Language({
  project,
  state,
  showError,
  retry,
}: {
  project: Project;
  state: LanguageState;
  showError: boolean;
  retry?: () => void;
}) {
  const { name } = LANGUAGES[state.lang];
  const status = languageStatus(state);
  const stopped = state.status === "failed" || state.status === "canceled";
  return (
    <li className={styles.language}>
      <h3 className={styles.name}>{name}</h3>
      <div>
        <Status tone={status.tone}>{status.text}</Status>
        {state.status === "running" && <ProgressBar value={state.progress} label={`${name} dub`} />}
        {state.status === "ready" && state.fit && (
          <p className="small number">Fit score {Math.round(state.fit.score)} of 100</p>
        )}
      </div>
      <Actions>
        {state.status === "ready" && (
          <>
            <LinkButton href={`/projects/${project.id}/edit/${state.lang}`}>
              Edit<span className="hidden"> {name}</span>
            </LinkButton>
            <LinkButton href={`/projects/${project.id}/results/${state.lang}`}>
              Results<span className="hidden"> of {name}</span>
            </LinkButton>
          </>
        )}
        {stopped && retry && (
          <Button onClick={retry}>
            Dub again<span className="hidden"> into {name}</span>
          </Button>
        )}
      </Actions>
      {state.status === "failed" && showError && (
        <div className={styles.wide}>
          <Problem error={state.error} />
        </div>
      )}
    </li>
  );
}

function Details({ project }: { project: Project }) {
  const router = useRouter();
  const { data: voices } = useProfiles();
  const [asking, setAsking] = useState(false);
  const remove = useAction(async () => {
    await call("delete", "/api/projects/{project_id}", { path: { project_id: project.id } });
    router.push("/");
  });
  const voice = project.profile_id
    ? (voices?.find((v) => v.id === project.profile_id)?.name ?? "…")
    : "Deleted";
  const facts = [
    ["Voice", voice],
    ["Accent", project.accent === "native" ? "Native pronunciation" : "Korean accent kept"],
    ["Recording", [project.has_video ? "Video" : "Audio", project.duration && duration(project.duration)].filter(Boolean).join(", ")],
    ["Created", dateTime(project.created_at)],
  ];
  return (
    <section className={page.stack} aria-labelledby="details">
      <h2 id="details">Details</h2>
      <dl className={styles.facts}>
        {facts.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <div>
        <Button
          danger
          onClick={() => {
            remove.clear();
            setAsking(true);
          }}
        >
          Delete project
        </Button>
      </div>
      {asking && (
        <ConfirmDelete
          title={`Delete “${project.name}”?`}
          busy={remove.busy}
          error={remove.error}
          onConfirm={() => void remove.start()}
          onClose={() => setAsking(false)}
        >
          <p>The recording, all its dubs and your edits are removed from this computer. This cannot be undone.</p>
        </ConfirmDelete>
      )}
    </section>
  );
}
