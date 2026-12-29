"use client";

import { useEffect, useEffectEvent, useMemo, useRef, useState } from "react";
import { call } from "@/api/client";
import { useJobs, useProjectRefresh, useReport, useSegments } from "@/api/hooks";
import type { Job, Lang, Project, Segment } from "@/api/types";
import { sentenceAt } from "@/lib/ab-player";
import { draftKey, useDrafts } from "@/lib/drafts";
import { plural } from "@/lib/format";
import { isActive, latestJob } from "@/lib/jobs";
import { LANGUAGES } from "@/lib/languages";
import { melodyScale } from "@/lib/melody";
import { useStored } from "@/lib/stored";
import { useAction } from "@/lib/use-action";
import { useAbPlayer, usePlayerValue } from "@/lib/use-player";
import { MelodyKey } from "./melody";
import { Player } from "./player";
import { NotReady, ProjectFrame } from "./project-frame";
import { Sentence } from "./sentence";
import { Button, Dialog, IconButton, LinkButton, Loading, Notice, Problem } from "./ui";
import page from "./page.module.css";
import styles from "./editor.module.css";

export function EditorPage({ id, lang }: { id: string; lang: Lang }) {
  return (
    <ProjectFrame id={id} section="edit" lang={lang}>
      {(project, jobs) =>
        project.languages.some((l) => l.lang === lang && l.status === "ready") ? (
          <Loader project={project} jobs={jobs} lang={lang} />
        ) : (
          <NotReady project={project} lang={lang} />
        )
      }
    </ProjectFrame>
  );
}

interface Props {
  project: Project;
  jobs: Job[];
  lang: Lang;
}

function Loader(props: Props) {
  const { data, error, mutate } = useSegments(props.project.id, props.lang);
  if (!data) {
    return error ? <Problem error={error} retry={() => mutate()} /> : <Loading label="Loading sentences" lines={6} />;
  }
  return (
    <Editor
      {...props}
      segments={data}
      onSegment={(changed) =>
        mutate((list) => list?.map((s) => (s.id === changed.id ? changed : s)), { revalidate: false })
      }
    />
  );
}

const DIALOG_KEYS: [string, string][] = [
  ["Space", "Play or pause"],
  ["O", "Switch between original and dub"],
  ["J", "Next sentence"],
  ["K", "Previous sentence"],
  ["E", "Edit the current sentence"],
  ["⌘ or Ctrl + Enter", "Save the translation while typing"],
];

/** Where a key press belongs to the focused control. */
function typing(target: EventTarget | null, key: string): boolean {
  if (!(target instanceof Element)) return false;
  if (target.closest("textarea, select, input:not([type=radio], [type=checkbox]), dialog")) return true;
  return key === " " && target.closest("button, a, input, [role=slider]") !== null;
}

function Editor({
  project,
  jobs,
  lang,
  segments,
  onSegment,
}: Props & { segments: Segment[]; onSegment: (segment: Segment) => Promise<unknown> }) {
  const { data: report } = useReport(project.id, lang, true);
  const { mutate: mutateJobs } = useJobs(project.id);
  const refresh = useProjectRefresh(project.id);
  const player = useAbPlayer(project.source_audio_url, report?.audio_url ?? null);
  const scale = useMemo(() => melodyScale(segments), [segments]);
  const starts = useMemo(() => segments.map((s) => s.start), [segments]);
  const drafts = useDrafts();
  const [open, setOpen] = useState<number | null>(null);
  const [help, setHelp] = useState(false);
  const [keys, setKeys] = useStored("shortcuts", "on");
  const rows = useRef(new Map<number, HTMLLIElement>());

  const current = usePlayerValue(player, (s) => sentenceAt(starts, s.time));
  const playing = usePlayerValue(player, (s) => s.playing);
  const words = segments[current]?.words ?? [];
  const word = usePlayerValue(player, (s) =>
    s.playing && s.side === "original" ? words.findIndex((w) => s.time >= w.start && s.time < w.end) : -1,
  );

  const addJob = (job: Job) => mutateJobs((list = []) => [job, ...list.filter((j) => j.id !== job.id)]);
  const show = (index: number, block: ScrollLogicalPosition = "nearest") => {
    const smooth = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    rows.current.get(index)?.scrollIntoView({ block, behavior: smooth ? "smooth" : "auto" });
  };

  // Follow the playback, unless the user is editing a sentence.
  const follow = useEffectEvent((index: number) => {
    if (!document.activeElement?.matches("textarea")) show(index);
  });
  useEffect(() => {
    if (playing && current >= 0) follow(current);
  }, [playing, current]);

  // The results screen links to a sentence.
  useEffect(() => {
    const wanted = Number(new URLSearchParams(window.location.search).get("sentence"));
    const index = segments.findIndex((s) => s.id === wanted - 1);
    if (index < 0) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setOpen(segments[index]!.id);
    player.seek(starts[index]!);
    requestAnimationFrame(() => show(index, "start"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function step(by: number) {
    const index = Math.max(0, Math.min(segments.length - 1, current + by));
    player.seek(starts[index] ?? 0);
    show(index);
  }

  const onKey = useEffectEvent((event: KeyboardEvent) => {
    if (keys !== "on" || help || event.defaultPrevented) return;
    if (event.metaKey || event.ctrlKey || event.altKey || typing(event.target, event.key)) return;
    const actions: Record<string, () => void> = {
      " ": () => player.toggle(),
      o: () => player.switchSide(),
      j: () => step(1),
      k: () => step(-1),
      e: () => {
        const index = Math.max(0, current);
        setOpen(segments[index]?.id ?? null);
        requestAnimationFrame(() => rows.current.get(index)?.querySelector("textarea")?.focus());
      },
    };
    const run = actions[event.key.toLowerCase()];
    if (!run) return;
    event.preventDefault();
    run();
  });
  useEffect(() => {
    const listen = (event: KeyboardEvent) => onKey(event);
    window.addEventListener("keydown", listen);
    return () => window.removeEventListener("keydown", listen);
  }, []);

  function play(index: number) {
    const s = segments[index]!;
    const next = starts[index + 1] ?? Infinity;
    // A dub may run into the pause after the sentence.
    player.playRange(s.start, Math.min(next, s.end + Math.min(0.8, s.prosody.pause_after ?? 0)));
  }

  return (
    <>
      <div className={page.stack}>
        <Output project={project} jobs={jobs} lang={lang} segments={segments} onJob={addJob} />
        <MelodyKey />
      </div>
      <ol className={styles.list} aria-label="Sentences">
        {segments.map((s, i) => (
          <Sentence
            key={s.id}
            ref={(element) => {
              if (element) rows.current.set(i, element);
              else rows.current.delete(i);
            }}
            projectId={project.id}
            lang={lang}
            segment={s}
            scale={scale}
            draft={drafts[draftKey(project.id, lang, s.id)]}
            job={latestJob(jobs, { kind: "regenerate", lang, segment_id: s.id })}
            canRegenerate={project.profile_id !== null}
            open={open === s.id}
            current={i === current}
            word={i === current ? word : -1}
            onOpen={(wanted) => setOpen(wanted ? s.id : null)}
            onPlay={() => play(i)}
            onSaved={(changed) => void onSegment(changed)}
            onSelected={(changed) => {
              void onSegment(changed);
              void refresh();
            }}
            onJob={(job) => void addJob(job)}
          />
        ))}
      </ol>
      <Player
        dock
        player={player}
        segments={segments}
        scale={scale}
        available={{ original: Boolean(project.source_audio_url), dub: Boolean(report) }}
        duration={project.duration ?? 0}
      >
        <IconButton look="plain" icon="keyboard" label="Keyboard shortcuts" onClick={() => setHelp(true)} />
      </Player>
      {help && (
        <Dialog title="Keyboard shortcuts" onClose={() => setHelp(false)}>
          <dl className={styles.keys}>
            {DIALOG_KEYS.map(([key, text]) => (
              <div key={key} style={{ display: "contents" }}>
                <dt>{key}</dt>
                <dd>{text}</dd>
              </div>
            ))}
          </dl>
          <label className={styles.check}>
            <input type="checkbox" checked={keys === "on"} onChange={(e) => setKeys(e.target.checked ? "on" : "off")} />
            Use single-key shortcuts
          </label>
          <Button onClick={() => setHelp(false)}>Close</Button>
        </Dialog>
      )}
    </>
  );
}

/** Whether the output files match the edits, and the button that rebuilds them. */
function Output({
  project,
  jobs,
  lang,
  segments,
  onJob,
}: Props & { segments: Segment[]; onJob: (job: Job) => Promise<unknown> }) {
  const state = project.languages.find((l) => l.lang === lang);
  const last = latestJob(jobs, { kind: "render", lang });
  const regenerating = jobs.some((j) => j.kind === "regenerate" && j.lang === lang && isActive(j));
  const stale = segments.filter((s) => s.stale).length;
  const render = useAction(async () => {
    await onJob(
      await call("post", "/api/projects/{project_id}/languages/{lang}/render", {
        path: { project_id: project.id, lang },
      }),
    );
  });
  const name = LANGUAGES[lang].name;
  if (isActive(last)) return null;
  const old = stale > 0 && (
    <p>
      {plural(stale, "sentence")} still {stale === 1 ? "has" : "have"} audio of the old text. Regenerate{" "}
      {stale === 1 ? "it" : "them"} first if you want the new text in the output.
    </p>
  );
  if (state?.needs_render) {
    return (
      <Notice
        tone="warn"
        title={`The ${name} output does not include your latest changes`}
        actions={
          <Button look="primary" disabled={render.busy || regenerating} onClick={() => void render.start()}>
            Rebuild output
          </Button>
        }
      >
        {regenerating ? <p>You can rebuild when the running sentences are finished.</p> : old}
        {last?.status === "failed" && render.error === undefined && <Problem error={last.error} />}
        {render.error !== undefined && <Problem error={render.error} />}
      </Notice>
    );
  }
  if (old) {
    return (
      <Notice tone="warn" title="Some audio is out of date">
        {old}
      </Notice>
    );
  }
  return (
    <div className={styles.bar}>
      <p className="quiet">
        {plural(segments.length, "sentence")}. The {name} output includes all your changes.
      </p>
      <LinkButton href={`/projects/${project.id}/results/${lang}`}>Results and downloads</LinkButton>
    </div>
  );
}
