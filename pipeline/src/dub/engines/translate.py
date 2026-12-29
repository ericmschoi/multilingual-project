"""Translation with a local language model."""

from __future__ import annotations

import gc
import json
import re

from ..types import Lang, Segment, Translation

NAMES = {
    Lang.EN: "English",
    Lang.JA: "Japanese",
    Lang.ZH: "Mandarin Chinese (Simplified)",
    Lang.FR: "French",
}
UNITS = {Lang.EN: "words", Lang.JA: "characters", Lang.ZH: "characters", Lang.FR: "words"}
# Units per second, fitted to the length of 24 VoxCPM2 clips per language (docs/decisions/0005).
RATES = {Lang.EN: 3.1, Lang.JA: 6.5, Lang.ZH: 5.6, Lang.FR: 4.0}
REGISTER = {
    Lang.EN: "casual: contractions and everyday words; formal: complete, polite sentences",
    Lang.JA: "casual: plain form (だ/である or colloquial); formal: です・ます",
    Lang.ZH: "casual: 口语, 你; formal: polite wording, 您 where someone is addressed",
    Lang.FR: "casual: tu and spoken French; formal: vous",
}

WON = {Lang.EN: "won", Lang.JA: "ウォン", Lang.ZH: "韩元", Lang.FR: "wons"}

SYSTEM = """You translate Korean speech into {name} for dubbing. The speaker's own voice will \
say your {name} text, so write what this person would naturally say in {name}, not a literal \
translation.

For each item:
1. "meaning": in plain Korean, what the speaker really means. Resolve idioms and irony. \
For example, "말이 안 되죠" about a price means "믿기 어려울 만큼 좋다".
2. "{key}": the line in {name}, and only in {name}.
3. "register": "casual" or "formal", matching the Korean speech level. {register}.
4. "emphasis": the {name} words that match Korean words in **double asterisks**, copied exactly \
from "{key}". Use [] if there are none.

Rules:
- Aim for target_{units} and never exceed max_{units}. Do not drop information to be shorter \
than the target.
- Keep names, numbers, dates and units exact. Money in 원 is South Korean won: write "{won}" and \
never convert it to another currency.
- Replace Korean fillers (음, 어, 그러니까) with natural {name} fillers, or drop them.
- Write numbers as spoken words. Do not use parentheses, notes, markdown or Korean characters.
- Write Korean names the way {name} readers expect.

Reply with a JSON array only: [{{"id": 0, "meaning": "...", "{key}": "...", \
"register": "...", "emphasis": []}}]"""

# Words that are common in one language and absent from the other. Shared ones, such as "a", "son"
# and "pour", say nothing about the language of a line.
COMMON = {
    Lang.EN: set(
        "the and is are was were to of it i you that this we he she they him her his them for with "
        "my your have had did do does so not what when there here hey something yes today "
        "yesterday tomorrow really very will can".split()
    ),
    Lang.FR: set(
        "le la les l un une des et est sont je j tu nous vous il elle ils elles ce ça de d du que "
        "qu qui mon mes tes ses avec dans sur ne pas mais très bien merci oui bonjour ici".split()
    ),
}


def system_prompt(lang: Lang) -> str:
    return SYSTEM.format(
        name=NAMES[lang],
        key=line_key(lang),
        register=REGISTER[lang],
        units=UNITS[lang],
        won=WON[lang],
    )


def line_key(lang: Lang) -> str:
    """The reply field for the line. Naming the language keeps the model in that language."""
    return f"line_in_{NAMES[lang].split()[0].lower()}"


def keeps_currency(korean: str, text: str, lang: Lang) -> bool:
    """False if an amount in won became another currency, which changes the amount."""
    if not re.search(r"[\d십백천만억조](여|\s)*원(?![가-힣]*(명|생))", korean):
        return True
    if re.search(r"달러|유로|위안|엔화|\d\s*엔", korean):
        return True  # another currency is mentioned too
    other = {
        Lang.EN: r"\b(yen|yuan|dollars?|euros?)\b",
        Lang.JA: r"[\d一二三四五六七八九十百千万億兆]\s*円(?!滑)|ドル|ユーロ|人民元",
        Lang.ZH: r"[\d一二三四五六七八九十百千万亿两几多]\s*元(?!旦)|日元|美元|欧元|人民币",
        Lang.FR: r"\b(yens?|yuans?|dollars?|euros?)\b",
    }[lang]
    return not re.search(other, text, re.IGNORECASE)


def right_language(text: str, lang: Lang) -> bool:
    """Reject replies in the wrong language. Short or ambiguous lines pass."""
    if re.search(r"[가-힣]", text):
        return False
    kana, han = re.search(r"[ぁ-ヿ]", text), re.search(r"[一-鿿]", text)
    if lang == Lang.JA:
        return bool(kana) or len(text) < 8
    if lang == Lang.ZH:
        return not kana and (bool(han) or len(text) < 8)
    if kana or han:
        return False
    words = re.findall(r"[^\W\d_]+", text.lower())
    own, other = COMMON[lang], COMMON[Lang.EN if lang == Lang.FR else Lang.FR]
    return sum(w in own for w in words) >= sum(w in other for w in words)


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


def max_units(seconds: float, lang: Lang, share: float = 1.08) -> int:
    return max(2, round(seconds * RATES[lang] * share))


def parse(reply: str, wanted: set[int], lang: Lang) -> dict[int, dict]:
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
        if not isinstance(row, dict) or not re.fullmatch(r"\d+", str(row.get("id"))):
            continue
        key = int(row["id"])
        if key not in wanted:
            continue
        text = str(row.get(line_key(lang)) or row.get("text") or "").replace("*", "").strip()
        if text and right_language(text, lang):
            good[key] = {**row, "text": text}
    return good


class LocalLLM:
    def __init__(self, model: str = "mlx-community/gemma-4-12B-it-4bit", batch: int = 8):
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
        system = system_prompt(lang)
        done: dict[int, Translation] = {}
        doubtful: dict[int, Translation] = {}
        for attempt in range(3):
            todo = [s for s in segments if s.id not in done]
            size = self.batch if attempt == 0 else 1
            for i in range(0, len(todo), size):
                part = todo[i : i + size]
                rows = [
                    {
                        "id": s.id,
                        "korean": marked(s),
                        f"target_{UNITS[lang]}": max_units(s.duration, lang, 0.95),
                        f"max_{UNITS[lang]}": max_units(budgets[s.id], lang),
                        "delivery": s.prosody.energy,
                    }
                    for s in part
                ]
                before = [s.text for s in segments if s.id < part[0].id][-2:]
                user = json.dumps(
                    {"target_language": NAMES[lang], "previous_sentences": before, "items": rows},
                    ensure_ascii=False,
                )
                korean = {s.id: s.text for s in part}
                for key, row in parse(self._ask(system, user, attempt), set(korean), lang).items():
                    good = keeps_currency(korean[key], row["text"], lang)
                    (done if good else doubtful)[key] = _translation(row, lang, budgets[key])
        # A wrong currency can be edited. A missing line would fail the whole language.
        return doubtful | done

    def shorten(self, segment: Segment, current: Translation, lang: Lang) -> Translation:
        limit = max(2, int(max_units(segment.duration, lang) * 0.8))
        system = system_prompt(lang)
        row = {
            "id": 0,
            "korean": marked(segment),
            f"target_{UNITS[lang]}": limit,
            f"max_{UNITS[lang]}": limit,
            "too_long_when_spoken": current.text,
            "register": current.register_,
        }
        user = f"Make this {NAMES[lang]} line clearly shorter. Keep the main meaning.\n"
        found = parse(self._ask(system, user + json.dumps([row], ensure_ascii=False)), {0}, lang)
        if 0 not in found or not keeps_currency(segment.text, found[0]["text"], lang):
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
