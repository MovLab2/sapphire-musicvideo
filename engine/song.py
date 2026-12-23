"""song.py: the song. Takes from YuE2-3B, each heard back by a speech recogniser; the take whose written words came
out best is the one the video is made to (the plugin cannot listen, so that is the measure; a person picks by ear on
the page and that pick wins). A song the person brought is heard the same way and used as it is.

YuE2 runs in ComfyUI, through ComfyUI's own YuE2 nodes (0.35 and newer), from the checkpoint ComfyUI's people packed
(Comfy-Org/YuE2): nothing of its own is installed for it, and ComfyUI keeps the card for songs, stills and video
alike. Until 0.9.0 it ran in the plugin's own conda env, as a separate program. YuE2 was chosen by ear: ACE-Step 1.5 XL was heard beside it (2026-11-29, both its models) and had an off-key piano and distorted
voices, where YuE2 is worth listening to. YuE2 decides the song's length itself, from the lyrics and the style.
Its licence lets an individual creator publish and sell what it makes (MODEL_LICENSE, permission of 2026-09-16)."""
import json, os, shutil, subprocess, threading, time, zlib
from pathlib import Path
from . import comfy, lib, plan
from .comfy import L

HERE = Path(__file__).parent
EARS = "mobiuslabsgmbh/faster-whisper-large-v3-turbo"   # the speech recogniser (faster-whisper's large-v3-turbo), 1.6 GB
EARS_FILES = ["config.json", "model.bin", "tokenizer.json", "vocabulary.*", "preprocessor_config.json"]
LISTEN = {                                              # the recognisers that write lyrics out of a song a person brought: (repo, GB, in words)
    "base": ("Systran/faster-whisper-base", 0.15, "Base: quick and small, rough on singing"),
    "medium": ("Systran/faster-whisper-medium", 1.5, "Medium"),
    "large-v3": ("Systran/faster-whisper-large-v3", 3.1, "Large v3: the most careful, the slowest"),
    "turbo": (EARS, 1.6, "Large v3 Turbo: nearly as careful, quick (the one that times the shots)")}
_child = [None]


def whole(repo): return lib.MODELS / "fetched" / (repo.replace("/", "--") + ".ok")


def cached(repo):
    """The folder of a Hugging Face repo in this computer's cache, or None. Only one that was fetched to the end counts
    (fetch() leaves a mark): a download that broke off leaves a folder with some of the files in it."""
    if not whole(repo).exists(): return None
    try:
        from huggingface_hub import constants
        snaps = Path(constants.HF_HUB_CACHE) / ("models--" + repo.replace("/", "--")) / "snapshots"
        full = [s for s in snaps.iterdir() if s.is_dir() and any(s.iterdir())] if snaps.is_dir() else []
        return max(full, key=lambda s: s.stat().st_mtime) if full else None
    except Exception:
        return None


def _cancel(hf_fetch, cancel):
    """{'cancel': cancel} where this Sapphire's download door takes one (2.17 and newer); an older one fetches to the end."""
    import inspect
    try: return {"cancel": cancel} if cancel and "cancel" in inspect.signature(hf_fetch.fetch).parameters else {}
    except (TypeError, ValueError): return {}


def fetch(what, handle=None, cancel=None):
    """Download the speech recogniser ('ears') through Sapphire's own download door."""
    from core import hf_fetch
    out = hf_fetch.fetch(EARS, patterns=EARS_FILES, handle=handle, **_cancel(hf_fetch, cancel))
    lib.write(whole(EARS), "fetched to the end\n")
    return out


def _tree(pid):
    import psutil
    try: p = psutil.Process(pid); return p.children(recursive=True) + [p]
    except psutil.Error: return []


def _end(ps):
    """Kill these processes at once (a model holding the card has nothing to save) and wait up to 10 s for them."""
    import psutil
    for p in ps:
        try: p.kill()
        except psutil.Error: pass
    psutil.wait_procs(ps, timeout=10)


def stop():
    """End the recogniser and anything it started (on Windows a child outlives its parent)."""
    p = _child[0]
    if p and p.poll() is None:
        ps = _tree(p.pid)
        threading.Thread(target=_end, args=(ps,), daemon=True).start()


def leftovers():
    """This plugin's recognisers (and song programs from before 0.9) that no job of this Sapphire is running: ones that outlived a
    Sapphire that crashed, was closed or restarted mid-song. Each holds the card until it is ended. Found by the
    script it runs, so nothing else on the computer is touched."""
    import psutil
    mine = {os.path.normcase(str(HERE / f)) for f in ("yue2_takes.py", "hear.py")}
    live = _child[0].pid if _child[0] and _child[0].poll() is None else None
    out = []
    for p in psutil.process_iter(["cmdline"]):
        try:
            if p.pid != live and mine & {os.path.normcase(a) for a in p.info["cmdline"] or ()}: out += _tree(p.pid)
        except psutil.Error: pass
    return out


def sweep():
    """End every leftover (see leftovers()). Returns how many processes were ended."""
    ps = leftovers()
    if ps: _end(ps)
    return len(ps)


def heard_in(f):
    """The languages a take's words file was heard in, or None when it has none."""
    w = f.with_suffix(".words.json")
    if not w.exists(): return None
    d = lib.read_json(w, [])
    return d.get("langs") if isinstance(d, dict) else ["en"]


def hear(files, langs=("en",)):
    """Word times for each take, kept beside it as <take>.words.json: [[word, start, end]]. The recogniser runs as a
    program of its own (hear.py), so a crash in its CUDA code ends that program and not Sapphire. If the card has no
    room it works on the CPU; if even the program dies on the card, it is run once more with the card hidden."""
    import sys
    langs = list(langs); todo = [f for f in files if heard_in(f) != langs]       # heard anew when the song's languages change
    if not todo: return
    where = str(cached(EARS) or fetch("ears"))                     # in the cache already: no network is touched
    job = todo[0].parent / "hear.json"; lib.write_json(job, {"model": where, "files": [str(f) for f in todo], "langs": langs})
    for f in todo: f.with_suffix(".words.json").unlink(missing_ok=True)
    for hide in (False, True):
        env = {**os.environ, "PYTHONUTF8": "1", **({"CUDA_VISIBLE_DEVICES": ""} if hide else {})}
        p = _child[0] = subprocess.Popen([sys.executable, str(HERE / "hear.py"), str(job)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                         text=True, encoding="utf-8", errors="replace", **lib.QUIET)
        if lib.STOP.is_set(): p.terminate()
        err = p.communicate()[1]; _child[0] = None; sweep()
        comfy.halt()
        if all(f.with_suffix(".words.json").exists() for f in todo): return
    raise RuntimeError("The speech recogniser could not hear the song: " + " ".join((err or "").split())[-500:])


def transcribe(f, ears="turbo", log=print, cancel=None):
    """What is sung in the file f, written out as lyrics with section marks (lyrics.py): {'lyrics', 'lang', 'ears'}.
    The recogniser is downloaded the first time it is asked for, then runs as a program of its own as hear() does."""
    import sys
    from core import hf_fetch
    from . import lyrics
    repo, gb, _ = LISTEN.get(ears) or LISTEN["turbo"]
    where = cached(repo)
    if not where:
        log(f"words: downloading the speech recogniser '{ears}' ({gb} GB), once")
        where = hf_fetch.fetch(repo, patterns=EARS_FILES, **_cancel(hf_fetch, cancel)); lib.write(whole(repo), "fetched to the end\n")
    d = lib.MODELS / "work" / "_heard"; d.mkdir(parents=True, exist_ok=True)
    out = d / f"{zlib.crc32(str(f).encode()):08x}_{ears}.json"; out.unlink(missing_ok=True)
    job = d / "job.json"; lib.write_json(job, {"mode": "lyrics", "model": str(where), "file": str(f), "out": str(out)})
    log(f"words: listening to the song with {ears}"); err = ""
    for hide in (False, True):
        env = {**os.environ, "PYTHONUTF8": "1", **({"CUDA_VISIBLE_DEVICES": ""} if hide else {})}
        p = _child[0] = subprocess.Popen([sys.executable, str(HERE / "hear.py"), str(job)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                         text=True, encoding="utf-8", errors="replace", **lib.QUIET)
        if lib.STOP.is_set(): p.terminate()
        err = p.communicate()[1]; _child[0] = None; sweep()
        comfy.halt()
        if out.exists(): break
    if not out.exists(): raise RuntimeError("The speech recogniser could not hear the song: " + " ".join((err or "").split())[-500:])
    got = lib.read_json(out); out.unlink(missing_ok=True)
    words = [w for s in got.get("segs") or [] for w in (s[3] if len(s) > 3 and s[3] else [])]
    return {"lyrics": lyrics.write(got.get("segs") or [], seconds(f)), "lang": str(got.get("lang") or "en"), "ears": ears, "words": words, "secs": seconds(f)}


def loudness(f, step=5.0):
    """How loud the song is, every `step` seconds: [dB], from ffmpeg alone. A section's words for whoever writes the
    shots: a quiet verse, a loud chorus."""
    n = int(8000 * step); args = [lib.tool("ffmpeg"), "-v", "error", "-i", str(f), "-af",
                                   f"aresample=8000,asetnsamples=n={n},astats=metadata=1:reset=1,ametadata=mode=print:key=lavfi.astats.Overall.RMS_level:file=-", "-f", "null", "-"]
    try: out = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, **lib.QUIET).stdout
    except Exception: return []
    got = []
    for line in out.splitlines():
        if "RMS_level=" in line:
            try: v = float(line.split("=", 1)[1])
            except ValueError: continue
            got.append(v if v > -120 else -120.0)                  # silence is -inf
    return got


seconds = lib.seconds


YUE = "Comfy-Org/YuE2"                                 # ComfyUI's own packing of YuE2-3B: one checkpoint (model, text side, VAE), open to all
CKPT = {"full": "yue2_3b_bf16.safetensors", "int8": "yue2_3b_int8_convrot.safetensors"}
GB = {"full": 7.8, "int8": 4.0}
NODES = "CheckpointLoaderSimple YuE2GenerateABC YuE2GenerateMusic ConditioningZeroOut EmptyYuE2LatentAudio KSampler VAEDecodeAudio SaveAudio".split()
LONGEST = 600.0                                        # seconds a take may run at most; YuE2 ends a song where its lyrics end
SLOWEST = 5400                                         # seconds ComfyUI is given for one take: a small card with the model partly in memory is slow


def precision():
    """'full' (YuE2 as it was made, bf16, 7.8 GB) or 'int8' (4 GB, for a smaller card). A person picks it in Settings,
    Models tab, by ear. An older 'fp8' choice reads as int8, the small one now."""
    return "int8" if lib.settings().get("song_precision") in ("int8", "fp8") else "full"


def key(song, prec=None):
    """The name the takes of these words, this style and this precision go by: other ones make other takes.
    Full precision keeps the names takes had before the choice existed, and the small model the names of the FP8
    takes before it: a video made to them finds them again instead of being given a new song."""
    parts = [song["style"], song["lyrics"]] + (["fp8"] if (prec or precision()) == "int8" else [])
    return f"{zlib.crc32(json.dumps(parts).encode()):08x}"


def _have(d, k):
    """The take numbers of key k already in folder d."""
    return sorted(int(f.stem.rsplit("_", 1)[1]) for f in d.glob(f"take_{k}_*.flac") if f.stem.rsplit("_", 1)[1].isdigit())


def used(sp):
    """The precision a video's song is made with: the one its takes were made with, while they are there (a video
    keeps its song when the setting changes; the setting is for songs not made yet), else the setting's."""
    song, d = sp["song"], sp["work"] / "song"
    was = lib.read_json(sp["work"] / "song.json").get("precision")
    for prec in [p for p in (was, precision(), "full", "int8") if p in CKPT]:
        if _have(d, key(song, prec)): return prec
    return precision()


def model(listed=None, prec=None):
    """The name ComfyUI knows the song model by (the checkpoint of this precision), or None."""
    return comfy.find("checkpoints", [CKPT[prec or precision()]], listed)


def graph(ckpt, style, lyrics, seed, out="musicvideo/song"):
    """One take: ComfyUI's own YuE2 nodes, as its text-to-music template wires them. The score (melody and chords)
    is planned first, then the song is sung to it; its length is the one YuE2 gives it."""
    text = {"clip": L("ckpt", 1), "style": style, "lyrics": lyrics, "seed": seed, "mode": "full"}
    return {"ckpt": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
            "abc": {"class_type": "YuE2GenerateABC", "inputs": {**text, "max_abc_tokens": 8192, "temperature": 0.7, "top_p": 0.9, "top_k": 30,
                                                                  "repetition_penalty": 1.005, "penalty_window": 100}},
            "sing": {"class_type": "YuE2GenerateMusic", "inputs": {**text, "abc": L("abc"), "max_duration": LONGEST, "temperature": 1.0, "top_p": 0.95, "top_k": 100,
                                                                     "repetition_penalty": 1.2}},
            "zero": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": L("sing")}},
            "lat": {"class_type": "EmptyYuE2LatentAudio", "inputs": {"seconds": L("sing", 1), "batch_size": 1}},
            "ks": {"class_type": "KSampler", "inputs": {"seed": seed, "steps": 32, "cfg": 1.0, "sampler_name": "dpm_2", "scheduler": "sgm_uniform", "denoise": 1.0,
                                                        "model": L("ckpt"), "positive": L("sing"), "negative": L("zero"), "latent_image": L("lat")}},
            "dec": {"class_type": "VAEDecodeAudio", "inputs": {"samples": L("ks"), "vae": L("ckpt", 2)}},
            "save": {"class_type": "SaveAudio", "inputs": {"audio": L("dec"), "filename_prefix": out}}}


def ready(prec=None):
    """None, or what is missing before a song can be made, in words a person can act on."""
    prec = prec or precision()
    try:
        c = comfy.client()[0]; listed = c.has("checkpoints")
        lack = [n for n in NODES if n not in set(c.info())]
    except Exception: return "ComfyUI does not answer (it makes the songs too)"
    if lack: return f"this ComfyUI has no YuE2 (it lacks {', '.join(lack[:3])}): update ComfyUI to 0.35 or newer"
    if model(listed, prec): return None
    other = "int8" if prec == "full" else "full"
    if model(listed, other):
        return f"the song model picked in Settings > Models is the {'small (int8)' if prec == 'int8' else 'full (bf16)'} one, and ComfyUI has the other ({CKPT[other]}): pick that one, or add {CKPT[prec]}"
    return f"the song model is not in ComfyUI yet ({CKPT[prec]}, in models/checkpoints): {comfy.get_it()}"


def sing(style, lyrics, todo, log, prec=None):
    """The takes `todo` ([(seed, path)]) made by ComfyUI, one after another, each saved as flac where asked."""
    why = ready(prec)
    if why: raise lib.Wrong("No song can be made yet: " + why)
    ckpt = model(None, prec)
    for seed, path in todo:
        t = time.time()
        try: got = [x for x in comfy.run(graph(ckpt, style, lyrics, seed), video=True, wait=SLOWEST) if x["kind"] == "audio"]
        except lib.Stopped: raise
        except Exception as e:
            words = str(e)
            if "out of memory" in words.lower() or "OutOfMemory" in words:
                raise lib.Wrong("The song model ran out of room on the card. Close other programs that use it (a local LLM, a game) and make it again, or pick the smaller song model (int8) in Settings > Models. Its words: " + words[-300:])
            raise
        if not got: raise RuntimeError("ComfyUI made the take but saved no sound")
        comfy.fetch(got[0], Path(path))
        log(f"  take_{seed}: {seconds(Path(path)):.0f} s of song in {time.time() - t:.0f} s")


def make(sp, picks, log=print):
    """Make (or find) the takes, hear them, choose one. Returns {'file', 'secs', 'heard', 'takes': {name: share heard}}."""
    song, d = sp["song"], sp["work"] / "song"; d.mkdir(parents=True, exist_ok=True)
    if song["file"]:
        src = song["file"]; f = d / f"given_{src.stat().st_size}_{int(src.stat().st_mtime)}{src.suffix.lower()}"      # another file brought: another name, heard anew
        if not f.exists(): shutil.copy(src, f)
        files = [f]
    else:
        prec = used(sp); k = key(song, prec); have = _have(d, k)
        n = song["takes"] or (max(have) - 1000 if have else comfy.counts()[0])      # takes made before stay the count: a card seen another way never drops one
        files = [d / f"take_{k}_{1001 + i}.flac" for i in range(n)]; todo = [(1001 + i, str(f.resolve())) for i, f in enumerate(files) if not f.exists()]
        if todo:
            log(f"song: {len(todo)} take{'s' if len(todo) > 1 else ''} from YuE2-3B in ComfyUI ({'full' if prec == 'full' else 'small'} model)")
            sing(song["style"], song["lyrics"], todo, log, prec)
    if any(heard_in(f) != song["langs"] for f in files) and comfy.local(): comfy.let_go()      # the recogniser wants a little of this card (a ComfyUI elsewhere is not in its way)
    hear(files, song["langs"])
    _, ls = plan.lines(song["lyrics"]); shares = {}
    for f in files:
        try: shares[f.stem] = round(plan.align(ls, lib.read_json(f.with_suffix(".words.json"), []), seconds(f))[1], 3)
        except lib.Wrong: shares[f.stem] = 0.0                     # a take in which almost nothing can be heard: never the pick
    best = picks.get("_song") if picks.get("_song") in shares else max(shares, key=shares.get)
    f = next(f for f in files if f.stem == best)
    facts = {"file": f"song/{f.name}", "secs": round(seconds(f), 3), "heard": shares[best], "takes": shares, "given": bool(song["file"]), **({} if song["file"] else {"precision": prec})}
    lib.write_json(sp["work"] / "song.json", facts)
    log("song: " + ", ".join(f"{k} {100 * v:.0f}%" for k, v in shares.items()) + f" of the written words heard; using {best}")
    return facts
