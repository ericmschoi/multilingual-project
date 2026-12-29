/** 75.3 -> "1:15", or "1:15.3" with tenths. */
export function clock(seconds: number, tenths = false): string {
  const total = Math.max(0, Number.isFinite(seconds) ? seconds : 0);
  const units = tenths ? Math.floor(total * 10 + 1e-6) / 10 : Math.floor(total + 1e-6);
  const minutes = Math.floor(units / 60);
  const rest = units - minutes * 60;
  return `${minutes}:${tenths ? rest.toFixed(1).padStart(4, "0") : String(rest).padStart(2, "0")}`;
}

/** Spoken form of a length, for example "1 min 5 s". */
export function duration(seconds: number): string {
  const total = Math.round(seconds);
  if (total < 60) return `${total} s`;
  const rest = total % 60;
  return rest ? `${Math.floor(total / 60)} min ${rest} s` : `${total / 60} min`;
}

export function fileSize(bytes: number): string {
  if (bytes < 1e6) return `${Math.max(1, Math.round(bytes / 1e3))} KB`;
  if (bytes < 1e9) return `${(bytes / 1e6).toFixed(bytes < 1e7 ? 1 : 0)} MB`;
  return `${(bytes / 1e9).toFixed(1)} GB`;
}

export function percent(share: number): string {
  return `${Math.round(share * 100)}%`;
}

export function dateTime(iso: string): string {
  return new Date(iso).toLocaleString("en-CA", { dateStyle: "medium", timeStyle: "short" });
}

export function plural(count: number, one: string, many = `${one}s`): string {
  return `${count} ${count === 1 ? one : many}`;
}
