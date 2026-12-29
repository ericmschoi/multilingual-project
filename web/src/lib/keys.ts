/**
 * The letter of a shortcut. A Korean or other non-Latin layout reports “ㅐ” for the O key,
 * so the position of the key counts then. Latin layouts such as AZERTY keep their own letters.
 */
export function shortcutKey(event: Pick<KeyboardEvent, "key" | "code">): string {
  const position = /^Key([A-Z])$/.exec(event.code)?.[1];
  return (position && !/^[a-z]$/i.test(event.key) ? position : event.key).toLowerCase();
}
