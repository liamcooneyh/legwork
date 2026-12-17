"""Keeps drafts in the candidate's own voice.

The patterns here are the cheap, certain half of the check. LLM.plain_voice is the other half: it
reads a draft against lines the candidate has approved and rejected. Both only cut or simplify.
"""

from __future__ import annotations

import re

# Stock turns of phrase, and what's wrong with each.
TELLS: list[tuple[re.Pattern, str]] = [(re.compile(p, re.I), why) for p, why in (
    (r"\bthe easy part\b|\b(?:messier|harder) (?:problem|part|half)\b", "stock contrast"),
    (r"\bnot (?:just|only|merely)\b", "'not just X' contrast"),
    (r"\b(?:isn|aren|wasn)['’]t\b[^.;!?]{1,60}[,;] (?:it|they)['’](?:s|re)\b", "'it isn't X, it's Y' contrast"),
    (r"\bthat['’]s (?:exactly )?how I(?:['’]ve)? (?:always )?work|\bthat(?:['’]s the)? habit\b", "line that explains the paragraph"),
    (r"\bwhere I (?:want to be|thrive|do my best work)\b", "stock closer"),
    (r"\b(?:the|your) (?:job )?(?:posting|listing|job description)\b", "quotes the posting back"),
    (r"\bI['’]m comfortable\b|\bmy stack\b", "stock phrase"),
    (r"\b(?:leverag|spearhead|seamless|synerg|delv)\w*|\bcutting-edge\b|\bpassionate\b|\bat the intersection\b", "buzzword"),
)]
# An exact count nobody would say out loud. Rounded ("about 80"), "400+", "40%", $ amounts, and years are fine.
EXACT = re.compile(r"(?<![\d$,.])(?!(?:19|20)\d\d\b)(?:\d{1,3}(?:,\d{3})+|\d{3,})(?![\d,]*[%+\d])")
ROUNDED = re.compile(r"(?:about|around|roughly|nearly|almost|over|more than|up to|some)\s+$", re.I)


def phrase_tells(text: str, never: list[str] | tuple = ()) -> list[str]:
    """Phrases that shouldn't be in finished writing: the stock ones, plus the candidate's own list."""
    found = [f"{m.group(0)!r}: {why}" for pattern, why in TELLS if (m := pattern.search(text))]
    found += [f"{n!r}: the candidate never writes this" for n in never
              if n.strip() and re.search(rf"(?<!\w){re.escape(n.strip())}(?!\w)", text, re.I)]
    return found


def tells(text: str, never: list[str] | tuple = ()) -> list[str]:
    """Everything in a draft that reads as stock writing."""
    counts = [f"{m.group(0)!r}: exact count" for m in EXACT.finditer(text)
              if not ROUNDED.search(text[:m.start()])]
    return phrase_tells(text, never) + counts[:3]


def plain_dashes(text: str) -> str:
    """En and em dashes as the plain hyphen the candidate types, for names and dates where a comma won't do."""
    return text.replace("—", "-").replace("–", "-")


def tidy(text: str) -> str:
    """Fixes that need no judgment: plain hyphens only (an em dash in a sentence becomes a comma), and no
    filler 'just'."""
    text = re.sub(r"\s*—\s*", ", ", text).replace("–", "-")

    def drop(m: re.Match) -> str:
        return m.group(1).upper() if m.group(0)[0] == "J" else m.group(1)
    # "not just" changes meaning without "just", so that one is left to the rewrite.
    return re.sub(r"(?<!not )(?<!n't )(?<!n’t )\b[Jj]ust (\w)", drop, text)


def drop_tells(text: str, never: list[str] | tuple = (), min_words: int = 90) -> str:
    """Remove sentences where a stock phrase survived the rewrite, unless that would gut the text."""
    paragraphs = []
    for para in text.split("\n"):
        kept = [s for s in re.split(r"(?<=[.!?])\s+", para) if not phrase_tells(s, never)]
        paragraphs.append(" ".join(kept))
    out = re.sub(r"\n{3,}", "\n\n", "\n".join(paragraphs)).strip()
    return out if len(out.split()) >= min_words else text


def repeated(text: str, others: list[str] | tuple, n: int = 6, at_least: int = 2) -> list[str]:
    """Runs of n or more words that also appear in at least `at_least` of the other texts."""
    def words(t: str) -> list[str]:
        return re.findall(r"[\w'’]+", t.lower())

    def grams(w: list[str]) -> set[tuple]:
        return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}

    other_grams = [grams(words(o)) for o in others]
    w, runs, end = words(text), [], -1
    for i in range(len(w) - n + 1):
        if sum(tuple(w[i:i + n]) in g for g in other_grams) < at_least:
            continue
        if runs and i <= end:
            runs[-1].extend(w[end:i + n])
        else:
            runs.append(list(w[i:i + n]))
        end = i + n
    return [" ".join(r) for r in runs]
