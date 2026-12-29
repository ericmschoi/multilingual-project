/** Only one thing plays at a time. Starting a player stops the previous one. */
let current: { owner: object; stop: () => void } | null = null;

export function claimPlayback(owner: object, stop: () => void): void {
  if (current && current.owner !== owner) current.stop();
  current = { owner, stop };
}

export function releasePlayback(owner: object): void {
  if (current?.owner === owner) current = null;
}
