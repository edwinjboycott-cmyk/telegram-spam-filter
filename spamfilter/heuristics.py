"""Spam scoring. Pure functions, no Telegram needed, so it is easy to test."""
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config.yaml"


def load_config(path=CONFIG_PATH):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


@dataclass
class Verdict:
    score: int
    reasons: list = field(default_factory=list)
    is_spam: bool = False


VOWELS = set("aeiouyAEIOUY")
NORMAL_CASE = re.compile(r"^(?:[A-Z]+|[a-z]+|(?:[A-Z][a-z]+)+)$")


def token_is_gibberish(tok: str) -> bool:
    """True for tokens like 'Qx7vTr' or 'Pz9Kw'; False for 'layla', 'McDonald'."""
    letters = [c for c in tok if c.isalpha()]
    digits = [c for c in tok if c.isdigit()]
    if len(tok) < 3:
        return False
    # Letters and digits mixed together inside one word.
    if letters and digits:
        return True
    if not letters or not all(c.isascii() for c in letters):
        return False
    # Normal words look like "anna", "ANNA", "Anna" or "McDonald"/"DeShawn".
    # Anything else (e.g. "YCyMD", "sZkqT") has odd capitals = gibberish.
    word = "".join(letters)
    if not NORMAL_CASE.match(word):
        return True
    # Long run with almost no vowels, e.g. "xkcdqwrt".
    if len(letters) >= 5 and sum(c in VOWELS for c in letters) / len(letters) < 0.15:
        return True
    return False


def name_is_random(name: str) -> bool:
    tokens = [t for t in re.split(r"[\s\-'.\u2019_]+", name or "") if t]
    if not tokens:
        return False
    return any(token_is_gibberish(t) for t in tokens)


def name_is_fancy(name: str) -> bool:
    """Name written in 'Mathematical Alphanumeric' letters (𝓢𝓾𝓷𝓷𝔂, 𝐉𝐨𝐬𝐞, 𝕄𝕒𝕪) - real people almost never do this."""
    return any(0x1D400 <= ord(c) <= 0x1D7FF for c in (name or ""))


# Optional greeting, then "are you / is this / is that" + one capitalised name, and nothing more.
WRONG_PERSON = re.compile(
    r"^(?i:(?:hi|hello|hey|hii|good (?:morning|afternoon|evening))\b[\s,.!]*)?"
    r"(?i:are you|is this|is that|is it)\s+(?:M(?:r|rs|s)\.?\s+)?[A-Z][a-z]+[\s?!.]*$"
)


# Any picture emoji, not only the ones listed in config.yaml (added after
# "Just a note from me. 🪴 Is everything going well?" slipped through with an unlisted 🪴).
EMOJI = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50\u2B55]")


# Emoji dropped into the middle of a sentence ("You're 😍 not just 😍 good-looking"): a letter or
# comma before it, a lower-case letter after it (added after a compliment opener slipped through).
MID_EMOJI = re.compile(
    r"[^\W\d_][,'\u2019]?\s*(?:[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50\u2B55][\uFE0F\u200D]*)+\s*(?=[a-z])")


def _norm(text: str) -> str:
    # Lower-case, strip emojis/punctuation so "Is this 🌈 a convenient time" still matches.
    t = (text or "").lower().replace("’", "'")
    t = re.sub(r"[^\w' ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def score_message(name, text, *, has_username, has_photo, is_first_message, config):
    w = config["weights"]
    v = Verdict(score=0)

    if name_is_random(name):
        v.score += w["random_name"]
        v.reasons.append("random_name")

    if name_is_fancy(name):
        v.score += w.get("fancy_name", 0)
        v.reasons.append("fancy_name")

    norm = f" {_norm(text)} "
    hits = [p for p in config["phrases"] if f" {_norm(p)} " in norm]
    if hits:
        v.score += min(len(hits) * w["phrase"], w["phrase_cap"])
        v.reasons.append("phrases=" + "|".join(hits))
        # A short message that is only a greeting ("Sup! What's going on?") = classic opener.
        if len(norm.split()) <= config.get("short_opener_words", 10):
            v.score += w.get("short_opener", 0)
            v.reasons.append("short_opener")

    # Message that is only keyboard junk, e.g. "]p1🤽5k7^-" (spam bots probing the account).
    toks = (text or "").split()
    if 0 < len(toks) <= 4 and all(token_is_gibberish(t) for t in toks):
        v.score += w.get("random_text", 0)
        v.reasons.append("random_text")

    # Greeting and nothing else: "Hello", "Hi!", "Good morning".
    words = norm.split()
    greet = set(config.get("greeting_words", []))
    if words and len(words) <= 3 and all(x in greet for x in words):
        v.score += w.get("bare_greeting", 0)
        v.reasons.append("bare_greeting")

    # "Hello, Are you Kevin" / "Is this Brian?" = wrong-number scam opener.
    if WRONG_PERSON.match((text or "").strip()):
        v.score += w.get("wrong_person", 0)
        v.reasons.append("wrong_person")

    raw = text or ""
    emo = [e for e in config["emojis"] if e in raw]
    if config.get("any_emoji", True):
        emo += [e for e in EMOJI.findall(raw) if e not in emo]
    # Avoid double-counting "❤️" and "❤".
    emo = [e for e in emo if not any(e != o and e in o for o in emo)]
    if emo:
        v.score += min(len(emo) * w["emoji"], w["emoji_cap"])
        v.reasons.append("emojis=" + "".join(emo))

    mid = len(MID_EMOJI.findall(raw))
    if mid:
        v.score += min(mid * w.get("mid_emoji", 0), w.get("mid_emoji_cap", 2))
        v.reasons.append(f"mid_emoji={mid}")

    if not has_username:
        v.score += w["no_username"]
        v.reasons.append("no_username")
    if not has_photo:
        v.score += w["no_photo"]
        v.reasons.append("no_photo")
    if is_first_message:
        v.score += w["first_message"]
        v.reasons.append("first_message")

    v.is_spam = v.score >= config["threshold"]
    return v
