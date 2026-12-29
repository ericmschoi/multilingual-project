"use client";

import { useState, type FormEvent } from "react";
import { apiUrl, call } from "@/api/client";
import { useConsent, useLimits, useProfiles } from "@/api/hooks";
import type { Limits, Profile } from "@/api/types";
import { duration, percent } from "@/lib/format";
import { jobStep } from "@/lib/jobs";
import { useAction } from "@/lib/use-action";
import { useLeaveWarning } from "@/lib/use-leave-warning";
import { resetVoiceForm, updateVoiceForm, useVoiceForm } from "@/lib/voice-form";
import { Clip } from "./clip";
import { Recorder, TakeRow, useTakeUrls, type Take } from "./recorder";
import { Button, ConfirmDelete, IconButton, LinkButton, Loading, Notice, Problem, ProgressBar } from "./ui";
import page from "./page.module.css";
import styles from "./voices.module.css";

export function Voices() {
  const profiles = useProfiles();
  // The profile that was made from the form; its result is shown in its place.
  const { madeId } = useVoiceForm();
  const made = profiles.data?.find((p) => p.id === madeId);
  return (
    <>
      <div className={page.head}>
        <h1>Voices</h1>
      </div>
      <div className={styles.columns}>
        <section className={page.stack} aria-labelledby="new-voice">
          <h2 id="new-voice">New voice</h2>
          <NewVoice
            made={made}
            onMade={(p) => {
              updateVoiceForm(() => ({ madeId: p.id }));
              void profiles.mutate((list = []) => [p, ...list]);
            }}
          />
        </section>
        <section className={page.stack} aria-labelledby="your-voices">
          <h2 id="your-voices">Your voices</h2>
          {profiles.data ? (
            profiles.data.length ? (
              <ul className={page.rows}>
                {profiles.data.map((p) => (
                  <Voice key={p.id} profile={p} onChange={() => profiles.mutate()} />
                ))}
              </ul>
            ) : (
              <p className="quiet">No voices yet. A voice you create appears here.</p>
            )
          ) : profiles.error ? (
            <Problem error={profiles.error} retry={() => profiles.mutate()} />
          ) : (
            <Loading label="Loading voices" />
          )}
        </section>
      </div>
    </>
  );
}

function NewVoice({
  made,
  onMade,
}: {
  made: Profile | undefined;
  onMade: (p: Profile) => void;
}) {
  const consent = useConsent();
  const limits = useLimits();
  const { statement, voice } = useVoiceForm();
  const setStatement = (take: Take | null) => updateVoiceForm(() => ({ statement: take }));
  const setVoice = (next: (list: Take[]) => Take[]) => updateVoiceForm((form) => ({ voice: next(form.voice) }));
  const [name, setName] = useState("My voice");
  const [asked, setAsked] = useState(false);
  useTakeUrls(statement ? [statement, ...voice] : voice);

  const create = useAction(async () => {
    const body = new FormData();
    body.append("consent", statement!.file);
    voice.forEach((t) => body.append("recordings", t.file));
    body.append("name", name.trim() || "My voice");
    onMade(await call("post", "/api/profiles", { body }));
  });

  const finished = made && made.status !== "failed";
  useLeaveWarning(!finished && (statement !== null || voice.length > 0));

  if (finished) {
    return (
      <Made
        profile={made}
        onAnother={() => {
          setAsked(false);
          resetVoiceForm();
        }}
      />
    );
  }

  const failure = consent.error ?? limits.error;
  if (failure && !(consent.data && limits.data)) {
    return (
      <Problem
        error={failure}
        retry={() => {
          void consent.mutate();
          void limits.mutate();
        }}
      />
    );
  }
  if (!consent.data || !limits.data) return <Loading label="Loading the voice form" lines={5} />;

  const problems = missing(statement, voice, limits.data);
  function submit(event: FormEvent) {
    event.preventDefault();
    setAsked(true);
    if (!problems.consent && !problems.voice) void create.start();
  }

  const total = voice.reduce((sum, t) => sum + (t.seconds ?? 0), 0);
  return (
    <form className={styles.steps} onSubmit={submit} noValidate>
      <div className={styles.step}>
        <h3>Read the consent statement aloud</h3>
        <p lang="ko" className={styles.statement}>
          {consent.data.statement}
        </p>
        <p>{consent.data.explanation}</p>
        <Recorder
          name="consent"
          recordLabel={statement ? "Record again" : "Record the statement"}
          limits={limits.data}
          onTakes={([take]) => take && setStatement(take)}
        />
        {statement && (
          <TakeRow take={statement} name="Consent statement" onRemove={() => setStatement(null)} />
        )}
        {asked && problems.consent && <p className={styles.missing}>{problems.consent}</p>}
      </div>

      <div className={styles.step}>
        <h3>Record your voice in Korean</h3>
        <ul className={styles.guide}>
          <li>
            Speak freely for one to five minutes. At least {duration(limits.data.min_profile_seconds)} of
            speech is needed.
          </li>
          <li>Include a calm part, an excited part and some laughter.</li>
          <li>Use the microphone and room of your videos, with music and fans off.</li>
          <li>Only your voice should be heard.</li>
        </ul>
        <Recorder
          name={`voice-${voice.length + 1}`}
          recordLabel={voice.length ? "Record another" : "Record your voice"}
          limits={limits.data}
          multiple
          onTakes={(takes) => setVoice((list) => [...list, ...takes])}
        />
        {voice.length > 0 && (
          <ul className={styles.takes}>
            {voice.map((t, i) => (
              <li key={t.id}>
                <TakeRow
                  take={t}
                  name={`Recording ${i + 1}`}
                  onRemove={() => setVoice((list) => list.filter((x) => x.id !== t.id))}
                />
              </li>
            ))}
          </ul>
        )}
        {total > 0 && <p className="quiet small number">{duration(total)} recorded in total</p>}
        {asked && problems.voice && <p className={styles.missing}>{problems.voice}</p>}
      </div>

      <div className={styles.step}>
        <h3>Name it and create the voice</h3>
        <div className={page.field}>
          <label htmlFor="voice-name">Name</label>
          <input
            id="voice-name"
            className={page.input}
            value={name}
            maxLength={200}
            onChange={(e) => setName(e.target.value)}
          />
        </div>
        {create.error !== undefined && <Problem error={create.error} />}
        {made?.status === "failed" && !create.busy && create.error === undefined && (
          <Problem error={made.error} />
        )}
        <div>
          <Button type="submit" look="primary" disabled={create.busy}>
            {create.busy ? "Sending recordings" : "Create voice"}
          </Button>
        </div>
      </div>
    </form>
  );
}

function missing(statement: Take | null, voice: Take[], limits: Limits) {
  const known = voice.every((t) => t.seconds !== null);
  const total = voice.reduce((sum, t) => sum + (t.seconds ?? 0), 0);
  return {
    consent: statement ? null : "Record or upload the consent statement.",
    voice: !voice.length
      ? "Add at least one voice recording."
      : known && total < limits.min_profile_seconds
        ? `Your recordings are ${duration(total)} long. Add more until you have at least ${duration(limits.min_profile_seconds)}.`
        : null,
  };
}

function Made({ profile, onAnother }: { profile: Profile; onAnother: () => void }) {
  if (profile.status === "processing") {
    return (
      <Notice title={`Creating “${profile.name}”`}>
        <p>{profile.job ? jobStep(profile.job) : "Starting"}</p>
        <ProgressBar value={profile.job?.progress ?? 0} label="Creating the voice" />
        <p className="quiet">You can leave this page. The voice appears in the list.</p>
      </Notice>
    );
  }
  return (
    <Notice
      tone="done"
      title={`“${profile.name}” is ready`}
      actions={
        <>
          <LinkButton href={`/new?voice=${profile.id}`} look="primary">
            Dub a recording
          </LinkButton>
          <Button onClick={onAnother}>Create another voice</Button>
        </>
      }
    >
      <p>The consent statement was recognized and your voice was measured.</p>
      <Facts profile={profile} />
    </Notice>
  );
}

function Facts({ profile }: { profile: Profile }) {
  const facts: [string, string | null][] = [
    ["Speech used", profile.speech_seconds === null ? null : duration(profile.speech_seconds)],
    ["Usual pitch", profile.f0_median_hz === null ? null : `${Math.round(profile.f0_median_hz)} Hz`],
    ["Consent match", profile.consent_match === null ? null : percent(profile.consent_match)],
  ];
  return (
    <dl className={styles.facts}>
      {facts.map(
        ([label, value]) =>
          value && (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ),
      )}
    </dl>
  );
}

function Voice({ profile, onChange }: { profile: Profile; onChange: () => void }) {
  const [asking, setAsking] = useState(false);
  const remove = useAction(async () => {
    await call("delete", "/api/profiles/{profile_id}", { path: { profile_id: profile.id } });
    onChange();
  });
  return (
    <li className={styles.voice}>
      <div className={styles.voiceHead}>
        <h3 className={styles.voiceName}>
          {profile.name}
          {profile.is_demo && <span className={styles.demo}>Demo</span>}
        </h3>
        <IconButton
          look="plain"
          icon="trash"
          label={`Delete ${profile.name}`}
          onClick={() => {
            remove.clear();
            setAsking(true);
          }}
        />
      </div>
      {profile.is_demo && <p className="quiet small">A sample voice for trying the app.</p>}
      {profile.status === "processing" && (
        <>
          <p className="small">{profile.job ? jobStep(profile.job) : "Starting"}</p>
          <ProgressBar value={profile.job?.progress ?? 0} label={`Creating ${profile.name}`} />
        </>
      )}
      {profile.status === "failed" && <Problem error={profile.error} />}
      {profile.status === "ready" && (
        <>
          <Facts profile={profile} />
          {profile.audio_url && (
            <Clip src={apiUrl(profile.audio_url)} label={`reference of ${profile.name}`}>
              <span className="small">Reference recording</span>
            </Clip>
          )}
        </>
      )}
      {asking && (
        <ConfirmDelete
          title={`Delete “${profile.name}”?`}
          busy={remove.busy}
          error={remove.error}
          onConfirm={() => void remove.start().then((ok) => ok && setAsking(false))}
          onClose={() => setAsking(false)}
        >
          <p>
            The voice and its recordings are removed from this computer. Finished dubs stay, but you
            cannot regenerate their sentences.
          </p>
        </ConfirmDelete>
      )}
    </li>
  );
}
