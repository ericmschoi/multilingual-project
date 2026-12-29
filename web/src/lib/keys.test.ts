import { expect, it } from "vitest";
import { shortcutKey } from "./keys";

it.each([
  ["o", "KeyO", "o"],
  ["O", "KeyO", "o"],
  ["ㅐ", "KeyO", "o"],
  ["ㅓ", "KeyJ", "j"],
  ["Process", "KeyE", "e"],
  ["a", "KeyQ", "a"], // AZERTY
  [" ", "Space", " "],
])("reads %s on %s as %s", (key, code, letter) => expect(shortcutKey({ key, code })).toBe(letter));
