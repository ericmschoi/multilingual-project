import type { paths } from "./schema";

/** A failed request, with text that can be shown to the user. */
export class ApiError extends Error {
  constructor(
    readonly code: string,
    message: string,
    readonly status = 0,
  ) {
    super(message);
  }
}

export const UNREACHABLE = "unreachable";

/** Address of a path of the API, for example of the audio_url of a profile. */
export function apiUrl(path: string): string {
  return `${process.env.API_URL ?? ""}${path}`;
}

type Method = "get" | "post" | "patch" | "delete";
type Methods<P extends keyof paths> = {
  [M in Method]: paths[P][M] extends { responses: unknown } ? M : never;
}[Method];
type Json<R> = R extends { content: { "application/json": infer B } } ? B : void;
type Reply<O> = O extends { responses: { 200: infer R } }
  ? Json<R>
  : O extends { responses: { 202: infer R } }
    ? Json<R>
    : void;
type PathParams<O> = O extends { parameters: { path: infer X } } ? { path: X } : { path?: undefined };
type Query<O> = O extends { parameters: { query?: infer X } } ? { query?: X } : { query?: undefined };
type Body<O> = O extends { requestBody: { content: { "application/json": infer B } } }
  ? { body: B }
  : O extends { requestBody: { content: { "multipart/form-data": unknown } } }
    ? { body: FormData }
    : { body?: undefined };

export type GetPath = {
  [P in keyof paths]: paths[P]["get"] extends { responses: unknown } ? P : never;
}[keyof paths];
export type GetReply<P extends GetPath> = Reply<paths[P]["get"]>;
export type GetInput<P extends GetPath> = PathParams<paths[P]["get"]> & Query<paths[P]["get"]>;

export function buildUrl(path: string, params: object = {}, query: object = {}): string {
  const url = path.replace(/\{(\w+)\}/g, (_, name: string) =>
    encodeURIComponent(String((params as Record<string, unknown>)[name])),
  );
  const search = new URLSearchParams(
    Object.entries(query).flatMap(([k, v]) => (v == null ? [] : [[k, String(v)]])),
  ).toString();
  return search ? `${url}?${search}` : url;
}

/** Call one operation of the contract. Paths, input and output are checked against the schema. */
export async function call<P extends keyof paths, M extends Methods<P>>(
  method: M,
  path: P,
  input: PathParams<paths[P][M]> & Query<paths[P][M]> & Body<paths[P][M]>,
): Promise<Reply<paths[P][M]>> {
  const { path: params, query, body } = input as { path?: object; query?: object; body?: unknown };
  const form = body instanceof FormData;
  let response: Response;
  try {
    response = await fetch(apiUrl(buildUrl(path, params, query)), {
      method: method.toUpperCase(),
      headers: body && !form ? { "content-type": "application/json" } : undefined,
      body: form ? body : body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw unreachable();
  }
  if (response.status === 204) return undefined as Reply<paths[P][M]>;
  const data: unknown = await response.json().catch(() => null);
  if (response.ok && data !== null) return data as Reply<paths[P][M]>;
  if (data && typeof data === "object" && "code" in data && "message" in data) {
    throw new ApiError(String(data.code), String(data.message), response.status);
  }
  throw unreachable(response.status);
}

function unreachable(status = 0): ApiError {
  return new ApiError(UNREACHABLE, "The dubbing service did not answer.", status);
}
