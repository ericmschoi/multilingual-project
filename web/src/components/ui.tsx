"use client";

import Link from "next/link";
import { useEffect, useRef, type ComponentProps, type ReactNode } from "react";
import { percent } from "@/lib/format";
import { describeProblem } from "@/lib/problems";
import { Icon, type IconName } from "./icon";
import styles from "./ui.module.css";

type Look = "outline" | "primary" | "plain";

function buttonClass(look: Look = "outline", danger = false, icon = false): string {
  return [
    styles.button,
    look !== "outline" && styles[look],
    danger && styles.danger,
    icon && styles.icon,
  ]
    .filter(Boolean)
    .join(" ");
}

type ButtonProps = ComponentProps<"button"> & { look?: Look; danger?: boolean };

export function Button({ look, danger, type = "button", ...rest }: ButtonProps) {
  return <button type={type} className={buttonClass(look, danger)} {...rest} />;
}

export function IconButton({ label, icon, look, danger, ...rest }: ButtonProps & { label: string; icon: IconName }) {
  return (
    <button type="button" className={buttonClass(look, danger, true)} aria-label={label} title={label} {...rest}>
      <Icon name={icon} />
    </button>
  );
}

export function LinkButton({ look, ...rest }: ComponentProps<typeof Link> & { look?: Look }) {
  return <Link className={buttonClass(look)} {...rest} />;
}

export function DownloadLink({ children, ...rest }: ComponentProps<"a">) {
  return (
    <a className={buttonClass()} download {...rest}>
      <Icon name="download" />
      {children}
    </a>
  );
}

type Tone = "info" | "warn" | "error" | "done";
const TONE_ICON: Record<Tone, IconName> = { info: "info", warn: "alert", error: "alert", done: "check" };

export function Notice({
  tone = "info",
  title,
  children,
  actions,
}: {
  tone?: Tone;
  title: ReactNode;
  children?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className={styles.notice} data-tone={tone} role={tone === "error" ? "alert" : "status"}>
      <Icon name={TONE_ICON[tone]} />
      <div className={styles.noticeBody}>
        <strong>{title}</strong>
        {children}
        {actions && <div className={styles.actions}>{actions}</div>}
      </div>
    </div>
  );
}

/** What happened, the detail from the API, and what to do about it. */
export function Problem({ error, retry, actions }: { error: unknown; retry?: () => void; actions?: ReactNode }) {
  const { title, message, advice } = describeProblem(error);
  return (
    <Notice
      tone="error"
      title={title}
      actions={
        (retry || actions) && (
          <>
            {retry && <Button onClick={retry}>Try again</Button>}
            {actions}
          </>
        )
      }
    >
      <p>{message}</p>
      {advice && <p>{advice}</p>}
    </Notice>
  );
}

export function ProgressBar({ value, label }: { value: number; label: string }) {
  return (
    <div
      className={styles.bar}
      role="progressbar"
      aria-label={label}
      aria-valuenow={Math.round(value * 100)}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuetext={percent(value)}
    >
      <span style={{ width: percent(value) }} />
    </div>
  );
}

export function Loading({ label, lines = 3 }: { label: string; lines?: number }) {
  return (
    <div className={styles.loading} role="status">
      <p className="hidden">{label}</p>
      {Array.from({ length: lines }, (_, i) => (
        <span key={i} style={{ width: `${88 - ((i * 23) % 50)}%` }} />
      ))}
    </div>
  );
}

export function Actions({ children }: { children: ReactNode }) {
  return <div className={styles.actions}>{children}</div>;
}

export type StatusTone = "ready" | "busy" | "warn" | "error" | "idle";

export function Status({ tone, children }: { tone: StatusTone; children: ReactNode }) {
  return (
    <span className={styles.status} data-tone={tone}>
      {children}
    </span>
  );
}

/** A modal dialog. Render it only while it is open. */
export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    const before = document.activeElement;
    dialog?.showModal();
    return () => {
      dialog?.close();
      if (before instanceof HTMLElement) before.focus();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      className={styles.dialog}
      aria-label={title}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
    >
      <h2>{title}</h2>
      {children}
    </dialog>
  );
}

export function ConfirmDelete({
  title,
  children,
  busy,
  error,
  onConfirm,
  onClose,
}: {
  title: string;
  children: ReactNode;
  busy: boolean;
  error?: unknown;
  onConfirm: () => void;
  onClose: () => void;
}) {
  return (
    <Dialog title={title} onClose={onClose}>
      {children}
      {error !== undefined && <Problem error={error} />}
      <div className={styles.actions}>
        <Button onClick={onClose}>Keep it</Button>
        <Button look="primary" danger disabled={busy} onClick={onConfirm}>
          {busy ? "Deleting" : "Delete"}
        </Button>
      </div>
    </Dialog>
  );
}
