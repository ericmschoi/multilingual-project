"use client";

import { useRouter } from "next/navigation";
import { useSWRConfig } from "swr";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { call } from "@/api/client";
import { useLimits, useProfiles } from "@/api/hooks";
import type { Accent, Lang, Limits } from "@/api/types";
import { checkFile, readSeconds } from "@/lib/files";
import { duration, fileSize } from "@/lib/format";
import { LANGS, LANGUAGES } from "@/lib/languages";
import { useAction } from "@/lib/use-action";
import { useLeaveWarning } from "@/lib/use-leave-warning";
import { Icon } from "./icon";
import { Button, LinkButton, Loading, Notice, Problem } from "./ui";
import page from "./page.module.css";
import styles from "./new-dub.module.css";

interface Chosen {
  file: File;
  seconds: number | null;
}

const ACCENTS: { value: Accent; name: string; hint: string }[] = [
  {
    value: "native",
    name: "Native pronunciation",
    hint: "You sound like someone who has always spoken the language.",
  },
  {
    value: "keep_korean",
    name: "Keep my Korean accent",
    hint: "You sound like yourself speaking a second language.",
  },
];

export function NewDub() {
  const profiles = useProfiles();
  const limits = useLimits();
  const ready = profiles.data?.filter((p) => p.status === "ready");
  const failure = profiles.error ?? limits.error;
  return (
    <>
      <div className={page.head}>
        <h1>New dub</h1>
      </div>
      {ready && limits.data ? (
        ready.length ? (
          <Form voices={ready} limits={limits.data} />
        ) : (
          <div className={page.empty}>
            <h2>You need a voice first</h2>
            <p>A dub is spoken in your own voice, so record a short sample and your consent.</p>
            <LinkButton href="/voices" look="primary">
              Set up your voice
            </LinkButton>
          </div>
        )
      ) : failure ? (
        <Problem
          error={failure}
          retry={() => {
            void profiles.mutate();
            void limits.mutate();
          }}
        />
      ) : (
        <Loading label="Loading voices" lines={5} />
      )}
    </>
  );
}

function Option({
  type,
  name,
  checked,
  onChange,
  title,
  hint,
}: {
  type: "radio" | "checkbox";
  name: string;
  checked: boolean;
  onChange: () => void;
  title: ReactNode;
  hint?: ReactNode;
}) {
  return (
    <label className={styles.option}>
      <input type={type} name={name} checked={checked} onChange={onChange} />
      <span>
        {title}
        {hint && <small>{hint}</small>}
      </span>
    </label>
  );
}

function Form({
  voices,
  limits,
}: {
  voices: { id: string; name: string; is_demo: boolean; f0_median_hz: number | null }[];
  limits: Limits;
}) {
  const router = useRouter();
  const [picked, setPicked] = useState<string | null>(null);
  const [media, setMedia] = useState<Chosen | null>(null);
  const [langs, setLangs] = useState<Lang[]>([]);
  const [accent, setAccent] = useState<Accent>("native");
  const [asked, setAsked] = useState(false);
  // The button stays off until the project page opens; a second press would dub the file twice.
  const [sent, setSent] = useState(false);
  const { mutate } = useSWRConfig();
  const here = useRef(false);
  useEffect(() => {
    here.current = true;
    return () => {
      here.current = false;
    };
  }, []);

  // A link can name the voice. Read it after hydration, since the page is prerendered.
  useEffect(() => {
    const wanted = new URLSearchParams(window.location.search).get("voice");
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (wanted) setPicked(wanted);
  }, []);
  const voice = voices.find((v) => v.id === picked) ?? voices[0]!;

  const create = useAction(async () => {
    const body = new FormData();
    body.append("media", media!.file);
    langs.forEach((l) => body.append("languages", l));
    body.append("profile_id", voice.id);
    body.append("accent", accent);
    const project = await call("post", "/api/projects", { body });
    void mutate((key) => Array.isArray(key) && key[0] === "/api/projects");
    // Do not pull the user back from another page.
    if (!here.current) return;
    setSent(true);
    router.push(`/projects/${project.id}`);
  });
  const sending = create.busy || sent;
  useLeaveWarning(create.busy);

  function submit(event: FormEvent) {
    event.preventDefault();
    setAsked(true);
    if (media && langs.length && !sending) void create.start();
  }

  return (
    <form className={styles.form} onSubmit={submit} noValidate>
      <fieldset>
        <legend>Voice</legend>
        <div className={styles.options}>
          {voices.map((v) => (
            <Option
              key={v.id}
              type="radio"
              name="voice"
              checked={v.id === voice.id}
              onChange={() => setPicked(v.id)}
              title={v.name}
              hint={[v.is_demo && "Demo voice", v.f0_median_hz && `Usual pitch ${Math.round(v.f0_median_hz)} Hz`]
                .filter(Boolean)
                .join(" · ")}
            />
          ))}
        </div>
      </fieldset>

      <div>
        <p className={styles.label}>Recording</p>
        <MediaField media={media} limits={limits} onChange={setMedia} />
        <p className="quiet small" style={{ marginTop: "var(--s2)" }}>
          Only your own voice can be dubbed. A recording of someone else is refused.
        </p>
        {asked && !media && <p className={styles.missing}>Choose a recording.</p>}
      </div>

      <fieldset>
        <legend>Languages</legend>
        <div className={styles.grid}>
          {LANGS.map((l) => (
            <Option
              key={l}
              type="checkbox"
              name="languages"
              checked={langs.includes(l)}
              onChange={() =>
                setLangs((list) =>
                  LANGS.filter((x) => (x === l ? !list.includes(l) : list.includes(x))),
                )
              }
              title={LANGUAGES[l].name}
              hint={l !== "en" && <span lang={LANGUAGES[l].tag}>{LANGUAGES[l].native}</span>}
            />
          ))}
        </div>
        {asked && !langs.length && <p className={styles.missing}>Choose at least one language.</p>}
      </fieldset>

      <fieldset>
        <legend>Accent</legend>
        <div className={styles.options}>
          {ACCENTS.map((a) => (
            <Option
              key={a.value}
              type="radio"
              name="accent"
              checked={a.value === accent}
              onChange={() => setAccent(a.value)}
              title={a.name}
              hint={a.hint}
            />
          ))}
        </div>
      </fieldset>

      {create.error !== undefined && <Problem error={create.error} />}
      <div>
        <Button type="submit" look="primary" disabled={sending}>
          {sending ? "Sending the recording" : "Start dubbing"}
        </Button>
      </div>
    </form>
  );
}

function MediaField({
  media,
  limits,
  onChange,
}: {
  media: Chosen | null;
  limits: Limits;
  onChange: (media: Chosen | null) => void;
}) {
  const [refused, setRefused] = useState<string | null>(null);
  const [over, setOver] = useState(false);
  const [reading, setReading] = useState(false);

  async function choose(files: FileList | null) {
    const file = files?.[0];
    if (!file) return;
    if (files.length > 1) return setRefused("Choose one file at a time.");
    setReading(true);
    const seconds = checkFile(file, limits) ? null : await readSeconds(file);
    setReading(false);
    const problem = checkFile(file, limits, seconds);
    setRefused(problem);
    onChange(problem ? null : { file, seconds });
  }

  if (media) {
    return (
      <div className={styles.chosen}>
        <div>
          <strong>{media.file.name}</strong>
          <p className="small number">
            {media.seconds !== null && `${duration(media.seconds)} · `}
            {fileSize(media.file.size)}
          </p>
        </div>
        <Button autoFocus onClick={() => onChange(null)}>
          Change
        </Button>
      </div>
    );
  }
  const types = limits.extensions.map((e) => e.slice(1).toUpperCase()).join(", ");
  return (
    <div className={page.tight}>
      <div
        className={styles.drop}
        data-over={over}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          void choose(e.dataTransfer.files);
        }}
      >
        <Icon name="upload" size={28} />
        <label htmlFor="media">{reading ? "Reading the file" : "Drop a file here or browse"}</label>
        <span className="quiet small" id="media-rules">
          One Korean audio or video file, up to {duration(limits.max_input_seconds)} and{" "}
          {fileSize(limits.max_upload_bytes)}. {types}.
        </span>
        <input
          id="media"
          type="file"
          accept={limits.extensions.join(",")}
          aria-describedby="media-rules"
          onChange={(e) => {
            void choose(e.target.files);
            e.target.value = "";
          }}
        />
      </div>
      {refused && (
        <Notice tone="error" title="This file cannot be dubbed">
          <p>{refused}</p>
        </Notice>
      )}
    </div>
  );
}
