"""director.py: the words a director works from, and the page's "write it from an idea" (the AI's own chat tools
write the same file through jobs.py, with this same guide).

The guide is the plugin's GUIDE.md, plus what holds on this computer: the person's own rules for every video, the
pictures a cast may name, and what the makers picked here cannot do."""
import logging
from pathlib import Path

from plugins.musicvideo.engine import lib, shoot, spec, stills

logger = logging.getLogger(__name__)
ROUNDS = 3                 # how often the model may be shown what its file still needs


# -- the two texts a person may rewrite: the guide a director reads, and what the judge looks for --------------------
# Kept in the plugin's data folder (backed up, never touched by an update). Empty or the same as the built-in: the
# built-in one is used. The judge's own words around them (the frames, the shot, the answer as JSON) are not
# editable, so no edit can stop its answer being read.

# How picky the judge is: what it looks for, and how many frames of a take it is shown (one every `every` seconds,
# from `least` to `most`; 16 is one sheet a model still sees faces on). The page shows each list as it is sent.
_NORMAL = ["the person is not the one described, or changes between frames (another face, other hair, other clothes)",
           "the camera moved in until the face fills the picture, when the first frame showed more",
           "a body that is wrong: an extra or missing arm, leg or hand, a second person who was not there, a smeared double in a window or a mirror",
           "a picture that is broken or melted",
           "in a take where the person sings, the mouth closed in every frame"]
LEVELS = {
    "easy": {"label": "Easy-going", "say": "Flag only what ruins the take", "every": 0, "least": 8, "most": 8,
             "look": ["the person turns into someone else (another face, other hair, other clothes)", "a second person who should not be there, or a copy of the person",
                      "a picture that is broken, melted or smeared"], "end": "Everything else is fine."},
    "normal": {"label": "Normal", "say": "Flag what would make a person have it made again", "every": 3.0, "least": 8, "most": 12, "look": _NORMAL, "end": "Small things are fine."},
    "picky": {"label": "Picky", "say": "Flag anything that came out wrong", "every": 2.0, "least": 8, "most": 16,
              "look": _NORMAL + ["hands: count the fingers; six, fused or melted fingers", "the face up close: teeth that are a strip or a blur, eyes that do not match or look different ways",
                                 "writing on signs, clothes or screens that is garbled", "clothes or hair that are not as described", "something that pops in or out between frames"],
              "end": "A small thing a person might let pass is still named, as minor."},
}


# What the judge looks for in a still (no motion in a picture), by level.
STILL_LOOK = {
    "easy": ["the person is not the one described, or not the person in picture R", "a second person who should not be there, or a copy of the person", "a picture that is broken, melted or smeared"],
    "normal": ["the person is not the one described, or not the person in picture R", "a second person who should not be there, or a copy of the person",
               "an extra or missing arm, leg or hand", "a picture that is broken, melted or smeared", "the framing is not the one asked for (a close-up asked, a full body drawn)",
               "writing on a sign, poster, screen or clothes that is gibberish: letters that do not spell real words"],
}
STILL_LOOK["picky"] = STILL_LOOK["normal"] + ["hands: count the fingers; six, fused or melted fingers", "teeth that are a strip or a blur, eyes that do not match or look different ways",
                                              "clothes or hair that are not as described"]


def still_look(lv):
    return "A draft cannot be used when it has: " + "; ".join(f"({i}) {x}" for i, x in enumerate(STILL_LOOK[lv], 1)) + "."


def level():
    """The judge's level from the settings: 'easy', 'normal' or 'picky'."""
    v = str(lib.settings().get("judge_level") or "normal")
    return v if v in LEVELS else "normal"


def look(lv):
    """What the judge at level `lv` is told to look for, as it is sent."""
    L = LEVELS[lv]
    return f"{L['say']}: " + "; ".join(f"({i}) {x}" for i, x in enumerate(L["look"], 1)) + f". {L['end']}"


def frames(lv, secs):
    """How many frames of a take of `secs` seconds the judge at level `lv` is shown."""
    L = LEVELS[lv]
    return L["least"] if not L["every"] else max(L["least"], min(L["most"], round(secs / L["every"])))


TEXTS = {"guide": ("_guide.md", lambda: (Path(__file__).parent / "GUIDE.md").read_text(encoding="utf-8")), "judge": ("_judge.txt", lambda: "")}      # judge: the person's own additions, none built in
MOST = 100_000


def _seen(): return lib.read_json(lib.DATA / "_texts.json")
def _sha(t): import hashlib; return hashlib.sha1(t.encode("utf-8")).hexdigest()[:12]


def using(which):
    """The text in use: the person's own, else the built-in."""
    fname, built = TEXTS[which]
    try: own = (lib.DATA / fname).read_text(encoding="utf-8")
    except OSError: own = ""
    return own if own.strip() else built()


def texts():
    """Both texts for the page: {'guide': {'text', 'built', 'own', 'stale'}, 'judge': {...}}. `stale`: the built-in
    one changed (an update) since the person wrote theirs."""
    out, seen = {}, _seen()
    for k, (fname, built) in TEXTS.items():
        b = built(); own = (lib.DATA / fname).is_file()
        out[k] = {"text": using(k), "built": b, "own": own, "stale": own and seen.get(k) not in (None, _sha(b))}
    return out


def texts_save(which, new):
    """Keep the person's own text; empty, or the same as the built-in, goes back to the built-in."""
    if which not in TEXTS: raise lib.Wrong("Which text: guide or judge")
    fname, built = TEXTS[which]; new = str(new or "").replace("\r\n", "\n"); b = built()
    if len(new) > MOST: raise lib.Wrong(f"At most {MOST} characters")
    seen = _seen()
    if not new.strip() or new.strip() == b.strip():
        (lib.DATA / fname).unlink(missing_ok=True); seen.pop(which, None)
    else:
        lib.write(lib.DATA / fname, new); seen[which] = _sha(b)
    lib.write_json(lib.DATA / "_texts.json", seen)
    return texts()


def guide(pictures=None):
    text = using("guide")
    rules = str(lib.settings().get("house_rules") or "").strip()
    if rules: text += "\n## This person's own rules for every video\n\n" + rules + "\n"
    if pictures is None:
        pictures = sorted(p.stem for p in lib.pictures().glob("*.png")) if lib.pictures().is_dir() else []
    text += "\n## Pictures a cast member's `ref:` may name\n\n" + (", ".join(pictures) if pictures else "None yet. Without one the person is invented; a person adds pictures on the page.") + "\n"
    notes = []
    for maker in (stills.maker, shoot.maker):
        try: notes.append(maker()["note"])
        except Exception as e: notes.append(str(e) if isinstance(e, lib.Wrong) else "")
    if any(notes): text += "\n## On this computer\n\n" + "\n".join(f"- {n}" for n in notes if n) + "\n"
    return text


def fenced(text):
    """The file out of a model's answer: what is inside its first code fence, or all of it."""
    import re
    m = re.search(r"```(?:yaml|yml)?\s*\n(.*?)(?:```|\Z)", text or "", re.S)          # an answer cut off before its closing fence still counts
    return (m.group(1) if m else text or "").strip() + "\n"


def write(idea, name="draft", ask=None):
    """A video's file written by the default model from one line of idea. Returns the text, checked: the model is
    shown what needs fixing up to ROUNDS times. `ask(messages) -> text` is for tests."""
    idea = " ".join(str(idea or "").split())[:2000]
    if not idea: raise lib.Wrong("Say what the video is about")
    ask = ask or _ask
    messages = [{"role": "system", "content": guide() + "\nYou write one video's file. Answer with the whole file in one ```yaml fence and nothing else. "
                 "Write lyrics of your own unless they are given: a simple core that circles, about three minutes of song at most. Twelve to twenty-five shots."},
                {"role": "user", "content": f"The video: {idea}"}]
    text, why = "", ""
    for _ in range(ROUNDS):
        answer = ask(messages); text = fenced(answer)
        if not text.strip(): raise lib.Wrong("The model wrote nothing.")
        try: spec.parse(text, name); return text
        except lib.Wrong as e: why = str(e)
        messages += [{"role": "assistant", "content": answer}, {"role": "user", "content": f"{why}\nSend the whole corrected file again in one ```yaml fence."}]
    raise Unfinished(text, why)


def shape(lyrics, words, secs, loud, step=5.0):
    """The song's sections in words for whoever writes its shots: when each one is, how loud, and its first line."""
    from plugins.musicvideo.engine import plan
    names, ls = plan.lines(lyrics)
    if not ls: return ""
    if words: plan.align(ls, words, secs)
    secs_ = plan.sections(names, ls, secs) if words else {}
    level = lambda a, b: [v for i, v in enumerate(loud) if a <= i * step < b] or [-60.0]
    means = {n: sum(level(a, b)) / len(level(a, b)) for n, (a, b, _) in secs_.items()}
    lo, hi = (sorted(means.values())[len(means) // 3], sorted(means.values())[2 * len(means) // 3]) if len(means) >= 3 else (-1e9, 1e9)
    clock = lambda t: f"{int(t // 60)}:{int(t % 60):02d}"
    out = [f"The song is {clock(secs)} long."]
    for n in names:
        first = next((l["text"] for l in ls if l["sec"] == n), "")
        if n in secs_:
            a, b, _ = secs_[n]; m = means[n]
            out.append(f"- [{n}] {clock(a)} to {clock(b)}, {'quiet' if m <= lo else 'loud' if m >= hi else 'medium'}" + (f': "{first}"' if first else ", no words"))
        else: out.append(f"- [{n}]" + (f': "{first}"' if first else ""))
    return "\n".join(out)


def fill(name, idea="", picture="", words=(), secs=0.0, loud=(), ask=None):
    """The rest of a video's file written by the default model around the song it already has: its lyrics and song
    are kept exactly as they are; the look, the cast (from `picture` when one is given), the places and the shots are
    written. Returns the checked text. `ask` is for tests."""
    import yaml
    from plugins.musicvideo.engine import spec
    text = spec.path(name).read_text(encoding="utf-8"); d = spec.raw(text); song = dict(d.get("song") or {})
    lyrics = str(song.get("lyrics") or "").strip()
    if not lyrics: raise lib.Wrong("The video has no lyrics yet: hear the song's words first (the Song tab)")
    picture = str(picture or "").strip()
    if picture and not lib.picture(picture): raise lib.Wrong(f"There is no picture named '{picture}'")
    ask = ask or _ask
    who = (f"The singer is the person in the picture named {picture}: cast them with ref: {picture}, and describe who they are and an outfit that suits the song. "
           if picture else "Invent the singer: one grown person who suits the song. ")
    messages = [{"role": "system", "content": guide() + "\nYou write the rest of one video's file for a song that already exists. Answer with the whole file in one ```yaml fence and nothing else. "
                 "Copy the song block exactly as it is given; never change its lyrics. Write film, cast, places (two to four) and the shots: about one shot for each section, "
                 "a few more for long ones, anchored with at: to a section or the first words of a line, and two to four cutaways to objects and places. "
                 "Let quiet sections be still and close, loud ones wide and moving. " + who},
                {"role": "user", "content": "The file so far:\n```yaml\n" + text.strip() + "\n```\n\n" + shape(lyrics, list(words), float(secs or 0), list(loud))
                 + "\n\n" + (f"What it should look like: {idea}" if str(idea or "").strip() else "Choose a look that suits the words.")}]
    why = ""
    for _ in range(ROUNDS):
        answer = ask(messages); got = fenced(answer)
        try: new = yaml.safe_load(got) or {}
        except yaml.YAMLError as e: new = {}; why = f"The YAML cannot be read: {e}"
        if isinstance(new, dict) and new:
            new["song"] = song; new["title"] = d.get("title") or new.get("title")               # the song and the person's title are theirs
            for k in ("set", "captions", "drafts", "thumbnail"):
                if d.get(k) is not None: new[k] = d[k]
            cast = new.get("cast") if isinstance(new.get("cast"), dict) else {}
            if picture and cast and not any(isinstance(c, dict) and c.get("ref") == picture for c in cast.values()):
                first = next(iter(cast)); cast[first] = {**(cast[first] or {}), "ref": picture}
            out = spec.dump(new)
            try: spec.parse(out, name); return out
            except lib.Wrong as e: why = str(e)
        elif not why: why = "The answer held no file."
        messages += [{"role": "assistant", "content": answer}, {"role": "user", "content": f"{why}\nSend the whole corrected file again in one ```yaml fence, with the song block exactly as given."}]
    raise Unfinished(spec.dump({**d}), why)


class Unfinished(lib.Wrong):
    """A file that still needs fixing after every round. `text` is what there is, kept for a person to finish."""
    def __init__(self, text, why):
        super().__init__(why); self.text = text


WHO = [""]                 # the model that answered last, for the page to name


def _ask(messages):
    from core import think
    from core.chat.llm_providers import get_generation_params
    from core.chat.llm_providers.resolve import ProviderRefused, providers_config, resolve
    try: sel = resolve("auto", "", private=False)
    except ProviderRefused as e: raise lib.Wrong(f"No model could be asked ({e})") from None
    if sel is None or sel.provider is None: raise lib.Wrong("No model is set up to write with. Check Settings > LLM.")
    params = {**get_generation_params(sel.key, sel.effective_model, providers_config()), "disable_thinking": True}
    params["max_tokens"] = max(int(params.get("max_tokens") or 0), 4000)       # a whole file is about that long
    WHO[0] = getattr(sel, "display_name", "") or str(getattr(sel, "key", ""))
    try: r = sel.provider.chat_completion(messages, None, params)
    except Exception as e:
        logger.warning(f"[musicvideo] the model could not be asked: {type(e).__name__}: {e}")
        raise lib.Wrong(f"The model could not be asked ({type(e).__name__}).") from None
    return think.strip(getattr(r, "content", "") or "")
