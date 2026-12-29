"use client";

import { useEffect, useRef } from "react";
import useSWR, { useSWRConfig, type SWRConfiguration } from "swr";
import { finishedKey, pollDelay } from "@/lib/jobs";
import { ApiError, call, type GetInput, type GetPath, type GetReply } from "./client";
import type { Job, Lang } from "./types";

const RETRY_MS = 2000;

function useGet<P extends GetPath>(
  path: P,
  input: GetInput<P> | null,
  poll?: (data: GetReply<P>) => number,
  options?: SWRConfiguration<GetReply<P>, ApiError>,
) {
  return useSWR<GetReply<P>, ApiError>(
    input && [path, input],
    () => call("get" as never, path, input as never) as Promise<GetReply<P>>,
    {
      // SWR waits longer after each failure, up to minutes. The service is local, so keep asking.
      onErrorRetry: (_error, _key, _config, revalidate, options) => {
        setTimeout(() => void revalidate(options), RETRY_MS);
      },
      shouldRetryOnError: (e) => e.status !== 404,
      refreshInterval: (data) => (data !== undefined && poll ? poll(data) : 0),
      ...options,
    },
  );
}

export const useHealth = () => useGet("/api/health", {}, () => 10_000);
export const useLimits = () => useGet("/api/limits", {}, undefined, { revalidateOnFocus: false });
export const useConsent = () => useGet("/api/consent", {}, undefined, { revalidateOnFocus: false });
export const useProfiles = () => useGet("/api/profiles", {}, pollDelay);
export const useProjects = () => useGet("/api/projects", {}, pollDelay);
export const useProject = (id: string) =>
  useGet("/api/projects/{project_id}", { path: { project_id: id } }, (p) => pollDelay([p, p.job]));
export const useJobs = (id: string) =>
  useGet("/api/jobs", { query: { project_id: id } }, pollDelay);
export const useSegments = (id: string, lang: Lang) =>
  useGet("/api/projects/{project_id}/languages/{lang}/segments", {
    path: { project_id: id, lang },
  });
export const useReport = (id: string, lang: Lang, ready: boolean) =>
  useGet(
    "/api/projects/{project_id}/languages/{lang}/result",
    ready ? { path: { project_id: id, lang } } : null,
  );

/** Reload everything about a project. */
export function useProjectRefresh(id: string) {
  const { mutate } = useSWRConfig();
  return () => mutate((key) => Array.isArray(key) && JSON.stringify(key).includes(JSON.stringify(id)));
}

/** Reload the project's data each time one of its jobs ends. */
export function useRefreshWhenJobsEnd(id: string, jobs: Job[] | undefined) {
  const refresh = useProjectRefresh(id);
  const key = jobs && finishedKey(jobs);
  const seen = useRef(key);
  useEffect(() => {
    if (seen.current !== undefined && key !== undefined && seen.current !== key) void refresh();
    seen.current = key;
  });
}
