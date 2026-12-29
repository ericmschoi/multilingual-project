"""Translation with a local language model."""

from __future__ import annotations

import gc
import json
import re

from ..types import Lang, Segment, Translation

NAMES = {
    Lang.EN: "English",
    Lang.JA: "Japanese",
    Lang.ZH: "Simplified Chinese (Mandarin)",
    Lang.FR: "French",
}
UNITS = {Lang.EN: "words", Lang.JA: "characters", Lang.ZH: "characters", Lang.FR: "words"}
# Comfortable speaking rate, in the units above per second.
RATES = {Lang.EN: 2.7, Lang.JA: 6.8, Lang.ZH: 4.6, Lang.FR: 3.0}
REGISTER = {
    Lang.EN: "casual: contractions and everyday words; formal: complete, polite sentences",
    Lang.JA: "casual: plain form (だ/である or colloquial); formal: です・ます",
    Lang.ZH: "casual: 口语, 你; formal: polite wording, 您 where someone is addressed",
    Lang.FR: "casual: tu and spoken French; formal: vous",
}

SYSTEM = """You translate Korean speech for dubbing into {name}. The speaker's own voice will say \
your text, so write what this person would naturally say, not a literal translation.

Rules:
- Keep the meaning, tone and speech level. Register means: {register}.
- Replace Korean fillers (음, 어, 그러니까) with natural {name} fillers, or drop them.
- Stay within max_{units} for each item. Prefer shorter wording over dropping information.
- Words in **double asterisks** were stressed by the speaker. Put the matching {name} words in \
"emphasis", copied exactly from your text.
- Write numbers as spoken words. Do not use parentheses, notes, markdown or Korean characters.
- Romanize or transliterate Korean names in the way {name} readers expect.

Reply with a JSON array only: \
[{{"id": 0, "text": "...", "register": "casual" or "formal", "emphasis": ["..."]}}]"""


def spoken_seconds(text: str, lang: Lang) -> float:
    """Estimate how long the text takes to say at a comfortable rate."""
    if UNITS[lang] == "words":
        words = re.findall(r"[^\W_]+(?:['’][^\W_]+)*", text)
        letters = sum(len(w) for w in words)
        # Long words take longer, so mix the word count with the letter count.
        return 0.5 * len(words) / RATES[lang] + 0.5 * letters / (RATES[lang] * 4.9)
    return len(re.findall(r"\w", text)) / RATES[lang]


def marked(segment: Segment) -> str:
    if not segment.words:
        return segment.text
    parts = []
    for w in segment.words:
        parts.append(f" **{w.text.strip()}**" if w.emphasized else w.text)
    return "".join(parts).strip()


def max_units(seconds: float, lang: Lang) -> int:
    return max(2, round(seconds * RATES[lang] * 1.08))


def parse(reply: str, wanted: set[int]) -> dict[int, dict]:
    """Read the JSON array from a reply, ignoring any text around it."""
    reply = re.sub(r"<think>.*?</think>", "", reply, flags=re.S)
    match = re.search(r"\[\s*\{.*\}\s*\]", reply, flags=re.S)
    try:
        rows = json.loads(match[0] if match else "")
    except json.JSONDecodeError:
        rows = []
        for item in re.findall(r"\{[^{}]*\}", reply):
            try:
                rows.append(json.loads(item))
            except json.JSONDecodeError:
                continue
    good = {}
    for row in rows:
        if not isinstance(row, dict) or row.get("id") not in wanted:
            continue
        text = str(row.get("text") or "").replace("*", "").strip()
        if text and not re.search(r"[가-힣]", text):
            good[row["id"]] = {**row, "text": text}
    return good


class LocalLLM:
    def __init__(self, model: str = "mlx-community/Qwen3.5-9B-MLX-4bit", batch: int = 8):
        self.model_id, self.batch = model, batch
        self._loaded = None

    def _ask(self, system: str, user: str, attempt: int = 0) -> str:
        from mlx_lm import generate, load
        from mlx_lm.sample_utils import make_sampler

        if self._loaded is None:
            self._loaded = load(self.model_id)
        model, tokenizer = self._loaded
        prompt = tokenizer.apply_chat_template(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            add_generation_prompt=True,
            enable_thinking=False,
        )
        sampler = make_sampler(temp=0.0 if attempt == 0 else 0.5)
        return generate(model, tokenizer, prompt, max_tokens=2400, sampler=sampler)

    def translate(
        self, segments: list[Segment], lang: Lang, budgets: dict[int, float]
    ) -> dict[int, Translation]:
        system = SYSTEM.format(name=NAMES[lang], register=REGISTER[lang], units=UNITS[lang])
        done: dict[int, Translation] = {}
        for attempt in range(3):
            todo = [s for s in segments if s.id not in done]
            size = self.batch if attempt == 0 else 1
            for i in range(0, len(todo), size):
                part = todo[i : i + size]
                rows = [
                    {
                        "id": s.id,
                        "korean": marked(s),
                        f"max_{UNITS[lang]}": max_units(budgets[s.id], lang),
                        "delivery": s.prosody.energy,
                    }
                    for s in part
                ]
                before = [s.text for s in segments if s.id < part[0].id][-2:]
                user = json.dumps({"previous_sentences": before, "items": rows}, ensure_ascii=False)
                for key, row in parse(
                    self._ask(system, user, attempt), {s.id for s in part}
                ).items():
                    done[key] = _translation(row, lang, budgets[key])
        return done

    def shorten(self, segment: Segment, current: Translation, lang: Lang) -> Translation:
        limit = max(2, int(max_units(segment.duration, lang) * 0.8))
        system = SYSTEM.format(name=NAMES[lang], register=REGISTER[lang], units=UNITS[lang])
        row = {
            "id": 0,
            "korean": marked(segment),
            f"max_{UNITS[lang]}": limit,
            "too_long_when_spoken": current.text,
            "register": current.register_,
        }
        user = "Rewrite this translation so it is clearly shorter. Keep the main meaning.\n"
        found = parse(self._ask(system, user + json.dumps([row], ensure_ascii=False)), {0})
        if 0 not in found:
            return current
        new = _translation(found[0], lang, segment.duration)
        return (
            new if spoken_seconds(new.text, lang) < spoken_seconds(current.text, lang) else current
        )

    def unload(self) -> None:
        self._loaded = None
        gc.collect()
        import mlx.core as mx

        mx.clear_cache()


def _translation(row: dict, lang: Lang, seconds: float) -> Translation:
    text = row["text"]
    stress = row.get("emphasis") if isinstance(row.get("emphasis"), list) else []
    return Translation(
        text=text,
        register="casual" if row.get("register") == "casual" else "formal",
        emphasis=[str(e) for e in stress if str(e) and str(e) in text],
        length_ratio=round(spoken_seconds(text, lang) / max(seconds, 0.1), 2),
    )
