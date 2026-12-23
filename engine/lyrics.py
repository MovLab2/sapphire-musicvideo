"""lyrics.py: the words of a song a person brought, written out as lyrics with section marks, from what a speech
recogniser heard (hear.py in its "lyrics" mode). A first draft for a person to correct, never the truth.

What the recogniser gives is segments of words with times. Here they become lines, and the lines become sections:
 - a line whose phrases come back elsewhere in the song is part of a chorus; a run of lines that do not is a verse
   (one after the second chorus is the bridge);
 - a pause of 2.5 s or more between lines also starts a new section;
 - quiet at the start is an [Intro], a long stretch without words a [Break], quiet at the end an [Outro]: marks with
   no words under them, so a shot can be anchored there.
Measured 2026-12-10 on YuE2 takes with known lyrics: large-v3-turbo with no voice-activity filter heard nearly every
line (the filter merged 25 s of song into one wrong line, so it is off, as in hear.py)."""
import re

GAP, BREAK, INTRO, OUTRO = 2.5, 8.0, 3.0, 4.0       # seconds: a new section, a [Break], an [Intro], an [Outro]
JUNK = re.compile(r"thank(s| you) for watching|subscribe|subt[ií]tulos|amara\.org|^[\s♪♫.\-]*$", re.I)
words_of = lambda s: re.findall(r"[a-z0-9']+", s.lower())


def _lines(segs):
    """Segments ([start, end, text, [[word, start, end]], logprob, no_speech]) as lines {'text', 't', 'end'}. A long
    segment is split where a sentence ends or a new line plainly begins (a capital after a lower-case word)."""
    out = []
    for s in segs:
        text, ws = " ".join(str(s[2]).split()), s[3] if len(s) > 3 and s[3] else []
        if not text or JUNK.search(text) or (len(s) > 5 and s[4] < -1.0 and s[5] > 0.5): continue
        parts = [text]
        if len(words_of(text)) >= 9:
            parts = [p for p in re.split(r"(?<=[.?!])\s+|(?<=[a-z])\s+(?=(?!I\b|I'\w)[A-Z][a-z])", text) if p.strip()]
        k = 0                                                         # the recogniser's words, handed out to the parts in order
        for p in parts:
            n = len(p.split()); mine = ws[k:k + n] if len(ws) >= k + n else []; k += n
            a = mine[0][1] if mine else s[0]; b = mine[-1][2] if mine else s[1]
            out.append({"text": p.strip().rstrip(","), "t": float(a), "end": float(b)})
    return out


def _repeats(lines):
    """For each line, whether its phrases come back in another line of the song: True for a chorus line. Phrases are
    runs of three words, so a line the recogniser split in two on one pass and not the next is still found."""
    grams = [{tuple(w[i:i + 3]) for i in range(len(w) - 2)} or {tuple(w)} for w in (words_of(l["text"]) for l in lines)]
    out = []
    for i, g in enumerate(grams):
        elsewhere = set().union(*(h for j, h in enumerate(grams) if abs(j - i) > 1)) if len(grams) > 2 else set()
        out.append(bool(g) and len(g & elsewhere) >= max(1, len(g) // 2))
    return out


def write(segs, dur):
    """Lyrics with section marks from what was heard, or '' when nothing was."""
    lines = _lines(segs)
    if not lines: return ""
    rep = _repeats(lines); runs = []
    for i, l in enumerate(lines):
        new = not runs or rep[i] != runs[-1]["rep"] or l["t"] - lines[i - 1]["end"] >= GAP
        if new: runs.append({"rep": rep[i], "lines": [], "t": l["t"]})
        runs[-1]["lines"].append(l)
    merged = []                                                       # a lone line that disagrees with the run before it (a verse line heard twice) stays in that run
    for r in runs:
        if merged and len(r["lines"]) == 1 and r["lines"][0]["t"] - merged[-1]["lines"][-1]["end"] < GAP: merged[-1]["lines"] += r["lines"]
        else: merged.append(r)
    out, choruses = [], 0
    if lines[0]["t"] >= INTRO: out.append("[Intro]\n")
    for i, r in enumerate(merged):
        if i and r["lines"][0]["t"] - merged[i - 1]["lines"][-1]["end"] >= BREAK: out.append("[Break]\n")
        if r["rep"]: choruses += 1
        mark = "Chorus" if r["rep"] else "Bridge" if choruses >= 2 else "Verse"
        out.append(f"[{mark}]\n" + "\n".join(l["text"] for l in r["lines"]) + "\n")
    if dur - lines[-1]["end"] >= OUTRO: out.append("[Outro]\n")
    return "\n".join(out)
