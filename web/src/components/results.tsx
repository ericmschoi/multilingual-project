"use client";

import Link from "next/link";
import { useMemo } from "react";
import { apiUrl } from "@/api/client";
import { useReport, useSegments } from "@/api/hooks";
import type { Download, Lang, Project, Report, SegmentReport } from "@/api/types";
import { dateTime, fileSize, percent } from "@/lib/format";
import { LANGUAGES } from "@/lib/languages";
import { melodyScale } from "@/lib/melody";
import { grade, GRADE_TEXT, metricInfo } from "@/lib/metrics";
import { useAbPlayer } from "@/lib/use-player";
import { Player } from "./player";
import { NotReady, ProjectFrame } from "./project-frame";
import { DownloadLink, LinkButton, Loading, Notice, Problem, Status } from "./ui";
import page from "./page.module.css";
import styles from "./results.module.css";

export function ResultsPage({ id, lang }: { id: string; lang: Lang }) {
  return (
    <ProjectFrame id={id} section="results" lang={lang}>
      {(project) =>
        project.languages.some((l) => l.lang === lang && l.status === "ready") ? (
          <Loader project={project} lang={lang} />
        ) : (
          <NotReady project={project} lang={lang} />
        )
      }
    </ProjectFrame>
  );
}

function Loader({ project, lang }: { project: Project; lang: Lang }) {
  const { data, error, mutate } = useReport(project.id, lang, true);
  if (!data) {
    return error ? <Problem error={error} retry={() => mutate()} /> : <Loading label="Loading results" lines={6} />;
  }
  return <Results project={project} lang={lang} report={data} />;
}

const KINDS: Record<Download["kind"], string> = {
  wav: "WAV, full quality",
  mp3: "MP3, small file",
  srt: "SRT subtitles",
  mp4: "MP4 video with the dub",
};

function Results({ project, lang, report }: { project: Project; lang: Lang; report: Report }) {
  const { data: segments = [] } = useSegments(project.id, lang);
  const scale = useMemo(() => melodyScale(segments), [segments]);
  const player = useAbPlayer(project.source_audio_url, report.audio_url);
  const { name } = LANGUAGES[lang];
  return (
    <div className={styles.sections}>
      <section className={page.stack} aria-labelledby="listen">
        <h2 id="listen">Listen and download</h2>
        {report.needs_render && (
          <Notice
            tone="warn"
            title="These files do not include your latest changes"
            actions={<LinkButton href={`/projects/${project.id}/edit/${lang}`}>Rebuild in the editor</LinkButton>}
          />
        )}
        <Player
          player={player}
          segments={segments}
          scale={scale}
          available={{ original: Boolean(project.source_audio_url), dub: true }}
          duration={project.duration ?? 0}
        />
        <div className={styles.downloads}>
          {report.downloads.map((d) => (
            <DownloadLink key={d.kind} href={apiUrl(d.url)} download={d.file_name}>
              <span>
                {KINDS[d.kind]} <span className="quiet small number">{fileSize(d.size)}</span>
              </span>
            </DownloadLink>
          ))}
        </div>
        <p className="quiet small">Built {dateTime(report.rendered_at)}</p>
      </section>
      <FitScores project={project} lang={lang} />
      <section className={page.stack} aria-labelledby="quality">
        <div className={page.tight}>
          <h2 id="quality">Quality of the {name} dub</h2>
          <p className="quiet">Averages over all sentences. The colored part of each scale is good.</p>
        </div>
        <Quality report={report} lang={lang} />
      </section>
      <section className={page.stack} aria-labelledby="sentences">
        <div className={page.tight}>
          <h2 id="sentences">Sentence by sentence</h2>
          <p className="quiet">
            Marked values are <span className={styles.fair}>fair</span> or{" "}
            <span className={styles.poor}>poor</span>. Open a sentence to try another take.
          </p>
        </div>
        <Table project={project} report={report} lang={lang} />
      </section>
    </div>
  );
}

function FitScores({ project, lang }: { project: Project; lang: Lang }) {
  const scored = project.languages.flatMap((l) => (l.fit ? [{ lang: l.lang, fit: l.fit }] : []));
  if (!scored.length) return null;
  return (
    <section className={page.stack} aria-labelledby="fit">
      <div className={page.tight}>
        <h2 id="fit">Voice–Language Fit Score</h2>
        <p className="quiet">
          How well each language suits your voice, from 0 to 100. It combines voice similarity (45%),
          naturalness (35%) and pitch range (20%).
        </p>
      </div>
      <ul className={styles.fit}>
        {scored.map(({ lang: l, fit }) => (
          <li key={l}>
            <h3 className={styles.fitName} data-current={l === lang}>
              {l === lang ? (
                LANGUAGES[l].name
              ) : (
                <Link href={`/projects/${project.id}/results/${l}`}>{LANGUAGES[l].name}</Link>
              )}
            </h3>
            <div className={styles.score}>
              <strong>{Math.round(fit.score)}</strong>
              <div className={styles.fitBar} data-current={l === lang} aria-hidden="true">
                <span style={{ width: `${Math.max(0, Math.min(100, fit.score))}%` }} />
              </div>
            </div>
            <dl className={styles.parts}>
              {(
                [
                  ["Voice", fit.similarity],
                  ["Natural", fit.naturalness],
                  ["Range", fit.range_match],
                ] as const
              ).map(([label, value]) => (
                <div key={label}>
                  <dt>{label}</dt>
                  <dd>{percent(value)}</dd>
                </div>
              ))}
            </dl>
            <p className={`${styles.explain} small`}>{fit.explanation}</p>
          </li>
        ))}
      </ul>
      {scored.length === 1 && <p className="quiet small">Dub another language to compare.</p>}
    </section>
  );
}

const TONE = { good: "ready", fair: "warn", poor: "error" } as const;

function Quality({ report, lang }: { report: Report; lang: Lang }) {
  return (
    <ul className={styles.metrics}>
      {metricInfo(lang, true).map((m) => {
        const value = report.metrics[m.key];
        const [low, high] = m.scale;
        const at = (v: number) => (Math.max(0, Math.min(1, (v - low) / (high - low))) * 100).toFixed(1);
        const result = value == null ? null : grade(m, value);
        return (
          <li key={m.key}>
            <div>
              <h3>{m.name}</h3>
              <p className="small quiet">{m.meaning}</p>
            </div>
            <p className={styles.value}>
              {value == null ? "–" : m.format(value)}
              <small>{m.unit}</small>
            </p>
            <div className={styles.range}>
              <div className={styles.gauge} aria-hidden="true">
                <span style={{ left: `${at(m.good[0])}%`, right: `${100 - Number(at(m.good[1]))}%` }} />
                {value != null && <i style={{ left: `${at(value)}%` }} />}
              </div>
              <p className="small quiet">Good: {m.goodText}</p>
            </div>
            {result ? (
              <Status tone={TONE[result]}>{GRADE_TEXT[result]}</Status>
            ) : (
              <span className="small quiet">Not measured</span>
            )}
          </li>
        );
      })}
    </ul>
  );
}

function Table({ project, report, lang }: { project: Project; report: Report; lang: Lang }) {
  const info = metricInfo(lang, false);
  return (
    <div className={styles.scroll} tabIndex={0} role="region" aria-labelledby="sentences">
      <table className={styles.table}>
        <thead>
          <tr>
            <th scope="col">Sentence</th>
            <th scope="col">Score</th>
            {info.map((m) => (
              <th key={m.key} scope="col" title={`${m.meaning} Good: ${m.goodText}.`}>
                {m.short}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {report.segments.map((s: SegmentReport) => (
            <tr key={s.segment_id}>
              <th scope="row">
                <Link
                  className={styles.open}
                  href={`/projects/${project.id}/edit/${lang}?sentence=${s.segment_id + 1}`}
                >
                  Sentence {s.segment_id + 1}
                </Link>
                {s.stale && (
                  <>
                    {" "}
                    <Status tone="warn">Audio has the old text</Status>
                  </>
                )}
                <p lang={LANGUAGES[lang].tag}>{s.translation}</p>
                <p lang="ko" className="quiet small">
                  {s.source_text}
                </p>
              </th>
              <td>{s.score === null ? "–" : Math.round(s.score * 100)}</td>
              {info.map((m) => {
                const value = s.metrics[m.key];
                if (value == null) return <td key={m.key}>–</td>;
                const result = grade(m, value);
                return (
                  <td key={m.key} data-grade={result}>
                    {m.format(value)}
                    {result !== "good" && <span className="hidden"> {GRADE_TEXT[result]}</span>}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
