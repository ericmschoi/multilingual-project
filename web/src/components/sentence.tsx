"use client";

import type { Ref } from "react";
import { apiUrl, call } from "@/api/client";
import type { Candidate, Job, Lang, Segment } from "@/api/types";
import type { AbPlayer } from "@/lib/ab-player";
import { changed, draftKey, setDraft, settleDraft, useDraft, type Draft } from "@/lib/drafts";
import { keepExisting, tokenize, toggleEmphasis } from "@/lib/emphasis";
import { clock } from "@/lib/format";
import { isActive } from "@/lib/jobs";
import { LANGUAGES } from "@/lib/languages";
import { estimateRatio, FIT_TEXT, lengthFit } from "@/lib/length";
import type { MelodyScale } from "@/lib/melody";
import { metricInfo, type MetricKey } from "@/lib/metrics";
import { useAction } from "@/lib/use-action";
import { usePlayerValue } from "@/lib/use-player";
import { Clip } from "./clip";
import { Icon } from "./icon";
import { LengthMeter } from "./length-meter";
import { MarkedText, SourceText } from "./marked-text";
import { Melody } from "./melody";
import { Actions, Button, Notice, Problem, Status } from "./ui";
import styles from "./editor.module.css";

interface Props {
  ref?: Ref<HTMLLIElement>;
  projectId: string;
  lang: Lang;
  segment: Segment;
  scale: MelodyScale;
  /** The latest regeneration of this sentence. */
  job: Job | undefined;
  canRegenerate: boolean;
  open: boolean;
  current: boolean;
  player: AbPlayer;
  onOpen: (open: boolean) => void;
  onPlay: () => void;
  onSaved: (segment: Segment) => void;
  onSelected: (segment: Segment) => void;
  onJob: (job: Job) => void;
}

export function Sentence(props: Props) {
  const { ref, segment, scale, lang, job, open, current, player, onOpen, onPlay } = props;
  const draft = useDraft(draftKey(props.projectId, lang, segment.id));
  const { translation } = segment;
  const number = segment.id + 1;
  const fit = translation && lengthFit(translation.length_ratio ?? 1);
  const energy = segment.prosody.energy ?? "neutral";
  return (
    <li ref={ref} className={styles.sentence} data-open={open} data-current={current} aria-label={`Sentence ${number}`}>
      <div className={styles.gutter}>
        <button type="button" className={styles.gutterPlay} onClick={onPlay}>
          <Icon name="play" size={18} />
          <span className="hidden">Play sentence {number}, at </span>
          <span className="number">{clock(segment.start)}</span>
        </button>
        {energy !== "neutral" && <span className="quiet small">{ENERGY[energy]}</span>}
      </div>
      <div className={styles.source}>
        <Melody segment={segment} scale={scale} />
        <p className={styles.text}>
          {current ? (
            <HeardText segment={segment} player={player} />
          ) : (
            <SourceText text={segment.source_text} words={segment.words} />
          )}
        </p>
        {open && <Delivery segment={segment} />}
      </div>
      <div className={styles.target}>
        {!open && translation && (
          <p className={styles.text}>
            <MarkedText
              text={draft?.text ?? translation.text}
              emphasis={draft?.emphasis ?? translation.emphasis ?? []}
              lang={lang}
            />
          </p>
        )}
        <div className={styles.states}>
          {open && (
            <label htmlFor={`text-${segment.id}`} className={styles.label}>
              Translation
            </label>
          )}
          {draft && <Status tone="warn">Not saved</Status>}
          {isActive(job) ? (
            <Status tone="busy">Regenerating</Status>
          ) : job?.status === "failed" ? (
            <Status tone="error">Regenerating failed</Status>
          ) : (
            segment.stale && <Status tone="warn">Audio has the old text</Status>
          )}
          {!open && fit && fit !== "fits" && (
            <Status tone={fit === "too-long" ? "error" : "warn"}>{FIT_TEXT[fit].label}</Status>
          )}
          <Button look="plain" aria-expanded={open} onClick={() => onOpen(!open)}>
            {open ? "Close" : "Edit"}
            <span className="hidden"> sentence {number}</span>
          </Button>
        </div>
        {open && translation && <Edit {...props} draft={draft} translation={translation} />}
      </div>
      {open && <Takes {...props} />}
    </li>
  );
}

/** The Korean sentence with the word underlined that the original is saying. */
function HeardText({ segment, player }: { segment: Segment; player: AbPlayer }) {
  const now = usePlayerValue(player, (s) =>
    s.playing && s.side === "original"
      ? segment.words.findIndex((w) => s.time >= w.start && s.time < w.end)
      : -1,
  );
  return <SourceText text={segment.source_text} words={segment.words} now={now} />;
}

const ENERGY = { calm: "Calm", neutral: "Neutral", excited: "Excited" };

/** How the original sentence was spoken. The dub aims for the same. */
function Delivery({ segment }: { segment: Segment }) {
  const { energy, syllables_per_second: pace, f0_median_hz: pitch, pause_after: pause } = segment.prosody;
  const facts = [
    ["Delivery", ENERGY[energy ?? "neutral"]],
    ["Pace", pace ? `${pace.toFixed(1)} syllables/s` : "–"],
    ["Pitch", pitch ? `${Math.round(pitch)} Hz` : "–"],
    ["Pause after", `${(pause ?? 0).toFixed(1)} s`],
  ];
  return (
    <dl className={styles.scores}>
      {facts.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function Edit({
  projectId,
  lang,
  segment,
  translation,
  draft,
  job,
  canRegenerate,
  onSaved,
  onJob,
}: Props & { draft: Draft | undefined; translation: NonNullable<Segment["translation"]> }) {
  const key = draftKey(projectId, lang, segment.id);
  const path = { project_id: projectId, lang, segment_id: segment.id };
  const saved: Draft = { text: translation.text, emphasis: translation.emphasis ?? [] };
  const value = draft ?? saved;
  const edit = (next: Draft) => setDraft(key, changed(next, translation));
  const empty = !value.text.trim();

  async function save() {
    if (!draft) return;
    const body = { text: draft.text, emphasis: keepExisting(draft.emphasis, draft.text, lang) };
    const result = await call("patch", "/api/projects/{project_id}/languages/{lang}/segments/{segment_id}", {
      path,
      body,
    });
    onSaved(result);
    settleDraft(key, draft, result.translation ?? translation);
  }
  const saving = useAction(save);
  const regenerating = useAction(async () => {
    await save();
    onJob(
      await call("post", "/api/projects/{project_id}/languages/{lang}/segments/{segment_id}/regenerate", { path }),
    );
  });
  const busy = saving.busy || regenerating.busy;
  const error = saving.error ?? regenerating.error;
  const ratio = translation.length_ratio ?? 1;

  return (
    <>
      <textarea
        id={`text-${segment.id}`}
        className={styles.area}
        lang={LANGUAGES[lang].tag}
        value={value.text}
        maxLength={1000}
        aria-keyshortcuts="Meta+Enter Control+Enter"
        onChange={(e) => edit({ text: e.target.value, emphasis: value.emphasis })}
        onKeyDown={(e) => {
          if (e.key === "Enter" && (e.metaKey || e.ctrlKey) && !empty) {
            e.preventDefault();
            void saving.start();
          }
        }}
      />
      <LengthMeter
        ratio={draft ? estimateRatio(ratio, translation.text, draft.text, lang) : ratio}
        estimated={Boolean(draft)}
      />
      <div role="group" aria-label="Stressed words" className={styles.length}>
        <span className="small quiet">Mark the stressed words. This is a note for you: the current voice model does not use it.</span>
        <div className={styles.tokens} lang={LANGUAGES[lang].tag}>
          {tokenize(value.text, lang, value.emphasis).map(
            (t, i) =>
              t.word && (
                <button
                  key={i}
                  type="button"
                  aria-pressed={t.stressed}
                  onClick={() =>
                    edit({
                      text: value.text,
                      emphasis: toggleEmphasis(keepExisting(value.emphasis, value.text, lang), t.text, t.stressed, lang),
                    })
                  }
                >
                  {t.stressed ? <em>{t.text}</em> : t.text}
                </button>
              ),
          )}
        </div>
      </div>
      {empty && <p className="small">Enter a translation before you save.</p>}
      <Actions>
        <Button
          look={draft || segment.stale ? "primary" : "outline"}
          disabled={busy || empty || isActive(job) || !canRegenerate}
          onClick={() => {
            saving.clear();
            void regenerating.start();
          }}
        >
          {draft ? "Save and regenerate" : "Regenerate"}
        </Button>
        {draft && (
          <>
            <Button
              disabled={busy || empty}
              onClick={() => {
                regenerating.clear();
                void saving.start();
              }}
            >
              Save only
            </Button>
            <Button look="plain" disabled={busy} onClick={() => setDraft(key, null)}>
              Undo changes
            </Button>
          </>
        )}
      </Actions>
      {!canRegenerate && (
        <p className="small quiet">The voice of this project was deleted, so no new audio can be made.</p>
      )}
      {error !== undefined && <Problem error={error} />}
      {job?.status === "failed" && error === undefined && <Problem error={job.error} />}
    </>
  );
}

const SHOWN: MetricKey[] = ["speaker_similarity", "mos", "error_rate", "f0_correlation", "duration_ratio"];

function Takes({ projectId, lang, segment, job, onSelected }: Props) {
  const info = metricInfo(lang, false).filter((m) => SHOWN.includes(m.key));
  const select = useAction(async (candidate: Candidate) => {
    onSelected(
      await call("post", "/api/projects/{project_id}/languages/{lang}/segments/{segment_id}/select", {
        path: { project_id: projectId, lang, segment_id: segment.id },
        body: { candidate_id: candidate.id },
      }),
    );
  });
  const number = segment.id + 1;
  return (
    <section className={styles.takes} aria-label={`Takes of sentence ${number}`}>
      <h3>Takes</h3>
      <p className="small quiet">Best score first. Compare them with the original sentence.</p>
      <ul>
        <li className={styles.take}>
          <Clip src={apiUrl(segment.source_audio_url)} label={`original sentence ${number}`}>
            <strong>Original</strong>
          </Clip>
          <span className="number">{(segment.end - segment.start).toFixed(1)} s</span>
          <span />
        </li>
        {segment.candidates.map((c, i) => (
          <li key={c.id} className={styles.take}>
            <Clip src={apiUrl(c.audio_url)} label={`take ${i + 1} of sentence ${number}`}>
              <span>
                <strong>Take {i + 1}</strong>
                <br />
                <span className="number">Score {Math.round(c.score * 100)}</span>
              </span>
            </Clip>
            <dl className={styles.scores}>
              {info.map((m) => {
                const value = c.metrics[m.key];
                return (
                  <div key={m.key}>
                    <dt>{m.short}</dt>
                    <dd>{value == null ? "–" : m.format(value)}</dd>
                  </div>
                );
              })}
            </dl>
            {c.id === segment.selected ? (
              <span className={styles.used}>
                <Icon name="check" /> In use
              </span>
            ) : (
              <Button disabled={select.busy || isActive(job)} onClick={() => void select.start(c)}>
                Use<span className="hidden"> take {i + 1}</span>
              </Button>
            )}
          </li>
        ))}
      </ul>
      {!segment.candidates.length && (
        <Notice title="No takes yet">
          <p>Regenerate the sentence to make some.</p>
        </Notice>
      )}
      {select.error !== undefined && <Problem error={select.error} />}
    </section>
  );
}
