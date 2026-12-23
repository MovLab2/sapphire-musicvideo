"""sets.py: a set, several videos played one after another as one long video (a lounge evening, a DJ set).

A set is a folder, user/musicvideo/_sets/<name>/, with its file (set.yaml), its state and the finished long video.
Each song in it stays an ordinary video, made, picked and redone on its own; a video that says `set: <name>` takes
the set's style, film, cast and places for whatever it leaves out (spec.parse). Making a set makes each song in turn
(only what changed is made again), then stitches the finished videos: each brought to one loudness, and joined as the
set says. A video that is a song of any set is made with no fade to black at either end (shoot.video): the set makes
its own joins.
  bridge      the model films what happens between the two songs (applause, a smile to the band, a step back to
              the microphone) from the last picture of one to the first picture of the next, with the room's own
              sound: one continuous evening. Each bridge is kept, and made again only when an end or its words change.
  crossfade   one song dissolves into the next, picture and sound
  fade N      out to black, N seconds of silence, in again (fade alone: 1.5 s; fade 0, or cut: straight on)
A video made before it was in a set still has its fades; a bridge to or from it is a crossfade instead, and said."""
import hashlib, json, re, shutil, subprocess, time, zlib
import numpy as np
import yaml

from . import lib, shoot, spec, stills, thumb
from .lib import Wrong, slug

XF, XF2, GAP, TARGET, ROOM = 2.5, 1.5, 1.5, -18.0, -34.0       # a crossfade over a video's own fades / with none, a fade's silence, the loudness of a song and of a bridge's room sound (dB, loud parts)
BRIDGE = "The audience applauds softly. She smiles, nods once to the band, and steps back to the microphone."
SOUND = "quiet murmuring voices, soft applause, glasses, no music"
BLANK = ("title: {title}\n\n# how each song goes into the next, unless the song says otherwise: bridge, crossfade, fade, fade 3, cut\njoin: bridge\n"
         "# what happens between two songs, filmed from the end of one to the start of the next (a song may have a bridge: of its own)\n"
         "bridge: " + BRIDGE + "\nbridge_secs: 8\nsound: " + SOUND + "\n\n"
         "# what the songs that say `set: {name}` take for what they leave out\nstyle: \nfilm: \ncast: {{}}\nplaces: {{}}\n\nsongs: []\n")


def names():
    d = lib.sets_dir()
    return sorted(p.name for p in d.iterdir() if p.is_dir() and (p / "set.yaml").exists()) if d.is_dir() else []


def must(name):
    """The set's name as it is kept, or Wrong. Looked up in the list, never joined into a path."""
    n = slug(name)
    if n not in names(): raise Wrong(f"There is no set named '{str(name)[:60]}'. The sets: {', '.join(names()) or 'none yet'}")
    return n


def path(name): return lib.sets_dir() / slug(name) / "set.yaml"
def state(name): return lib.read_json(lib.sets_dir() / slug(name) / "state.json")
def rev(text): return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def put(name, **kw):
    st = state(name); st.update(kw); lib.write_json(lib.sets_dir() / slug(name) / "state.json", st); return st


_lens = {}


def length(f):
    """A finished video's length, asked of ffprobe once for each version of the file."""
    k = (str(f), f.stat().st_mtime)
    if k not in _lens: _lens[k] = lib.seconds(f)
    return _lens[k]


def final(name):
    d = lib.sets_dir() / slug(name)
    got = [p for p in d.glob(f"{slug(name)}*.mp4") if not p.name.startswith(".")] if d.is_dir() else []
    return max(got, key=lambda p: p.stat().st_mtime) if got else None


def thumb_path(name): return lib.sets_dir() / slug(name) / "thumbnail.jpg"


def thumbnail(name, sp, picks, log=print):
    """The set's thumbnail: a still of one of its songs (the first, unless the file says) with the set's title in neon.
    `picks(video)` is that video's picked drafts. Raises Wrong (or RuntimeError: no stills yet) when it cannot be drawn."""
    t = sp["thumbnail"]
    if not t["song"]: raise Wrong("The set has no songs yet.")
    vs = spec.load(t["song"]); shot = t["still"] or thumb.pick(vs)
    if shot not in {s["name"] for s in vs["shots"]}: raise Wrong(f"thumbnail.still: '{shot}' is not a shot of the song '{t['song']}'")
    out = thumb.draw(stills.path(vs, shot, picks(t["song"])), t["text"], thumb_path(name)); log(f"thumbnail: from {t['song']}, still {shot}")
    return out


def join_of(v, where="join"):
    """('crossfade', 2.5) or ('fade', seconds) from the words of a join; Wrong when they are not one."""
    w = " ".join(str(v if v is not None else "").lower().split())
    if w == "bridge": return ("bridge", 0.0)
    if w in ("", "crossfade", "cross", "xfade"): return ("crossfade", XF)
    if w == "cut": return ("fade", 0.0)
    m = re.fullmatch(r"fade(?:\s+(\d+(?:\.\d+)?)\s*s?)?", w)
    if m and (m.group(1) is None or float(m.group(1)) <= 10): return ("fade", float(m.group(1)) if m.group(1) else GAP)
    raise Wrong(f"{where}: '{v}' is not a join. One of: bridge, crossfade, fade, fade 3 (seconds of silence, at most 10), cut")


def words(j): return j[0] if j[0] in ("bridge", "crossfade") else "cut" if not j[1] else "fade" if j[1] == GAP else f"fade {j[1]:g}"


def parse(text, videos=None):
    """The set from its file's text, checked: {'title', 'join', 'songs': [{'name', 'join'}]}. `videos` (the names of the
    videos there are) checks that every song is one. Raises Wrong with everything that needs fixing."""
    d = spec.raw(text); bad = []
    title = " ".join(str(d.get("title") or "").split()) or "Set"
    try: default = join_of(d.get("join"))
    except Wrong as e: bad.append(str(e)); default = ("crossfade", XF)
    if d.get("songs") is not None and not isinstance(d["songs"], list): bad.append("songs: a list, one video's name on each line starting with '- '")
    secs = spec.seconds(d.get("bridge_secs")) if d.get("bridge_secs") not in (None, "") else 8.0
    if secs is None or not 3 <= secs <= 12: bad.append("bridge_secs: 3 to 12 seconds"); secs = 8.0
    songs, seen = [], set()
    for i, s in enumerate(d.get("songs") or [], 1):
        if isinstance(s, dict) and len(s) == 1 and "name" not in s: s = {"name": next(iter(s)), "join": next(iter(s.values()))}      # - opener: fade 3
        n = slug(s.get("name") if isinstance(s, dict) else s)
        if not n: bad.append(f"songs[{i}]: the name of a video"); continue
        if n in seen: bad.append(f"songs: '{n}' is in it twice (a reprise is a video of its own)")
        if videos is not None and n not in videos: bad.append(f"songs: there is no video named '{n}'")
        try: j = join_of(s.get("join"), f"songs: {n}") if isinstance(s, dict) and s.get("join") not in (None, "") else default
        except Wrong as e: bad.append(str(e)); j = default
        own = " ".join(str(s.get("bridge") or "").split()) if isinstance(s, dict) else ""
        seen.add(n); songs.append({"name": n, "join": j, "bridge": own or " ".join(str(d.get("bridge") or BRIDGE).split())})
    th = d.get("thumbnail") or {}
    if not isinstance(th, dict): bad.append("thumbnail: {song: a song of the set, still: a shot of that song, text: the words on it}"); th = {}
    tsong = slug(th.get("song")) if th.get("song") not in (None, "") else None
    if tsong and tsong not in seen: bad.append(f"thumbnail.song: '{th['song']}' is not a song of this set")
    thumbnail = {"song": tsong or (songs[0]["name"] if songs else None), "still": slug(th["still"]) if th.get("still") not in (None, "") else None,
                 "text": " ".join(str(th.get("text") or "").split()) or title}
    if bad: raise Wrong("The set needs fixing:\n  " + "\n  ".join(bad))
    return {"title": title, "join": default, "songs": songs, "thumbnail": thumbnail, "secs": secs, "sound": " ".join(str(d.get("sound") or SOUND).split()), "film": " ".join(str(d.get("film") or "").split())}


def holding(video):
    """The sets that have the video as a song (its file is then made with no fades)."""
    out = []
    for n in names():
        try:
            if video in [s["name"] for s in parse(path(n).read_text(encoding="utf-8"))["songs"]]: out.append(n)
        except (Wrong, OSError): pass
    return out


def load(name, videos=None):
    return parse(path(must(name)).read_text(encoding="utf-8"), videos)


def create(title):
    title = " ".join(str(title or "").split())[:120] or "Untitled set"
    base = slug(title).lstrip("_") or "set"; name, n = base, 2
    while name in names(): name = f"{base[:59 - len(str(n))]}_{n}"; n += 1
    lib.write(path(name), BLANK.format(title=yaml.safe_dump(title, allow_unicode=True, width=10 ** 6).removesuffix("\n...\n").strip(), name=name))
    return name


def save(name, text, was=None):
    name = must(name); old = path(name).read_text(encoding="utf-8")
    if was and was != rev(old): raise Wrong("The set's file changed since you loaded it. Load it again, then make your change.")
    text = str(text).replace("\r\n", "\n")
    if len(text) > 200_000: raise Wrong("The file is too long")
    spec.raw(text)                                                    # text that is no file at all is not kept
    if text != old: lib.write(path(name), text)
    return rev(text)


def delete(name):
    shutil.rmtree(lib.sets_dir() / must(name))


def edit(name, op, video="", by=0, join=None, videos=()):
    """One change to the list of songs, written back to the file: add, remove, move (by -1 or 1), or join (how
    `video` goes into the next; '' for the set's own). Comments in the file are not kept."""
    name = must(name); d = spec.raw(path(name).read_text(encoding="utf-8"))
    songs = [s if isinstance(s, dict) else {"name": s} for s in d.get("songs") or []]
    songs = [{"name": next(iter(s)), "join": next(iter(s.values()))} if len(s) == 1 and "name" not in s else s for s in songs]
    at = next((i for i, s in enumerate(songs) if slug(s.get("name")) == slug(video)), None)
    if op == "add":
        if slug(video) not in videos: raise Wrong(f"There is no video named '{video}'")
        if at is not None: raise Wrong(f"'{video}' is in the set already")
        songs.append({"name": slug(video)})
    elif at is None: raise Wrong(f"'{video}' is not in the set")
    elif op == "remove": songs.pop(at)
    elif op == "move":
        j = at + (1 if int(by) > 0 else -1)
        if 0 <= j < len(songs): songs[at], songs[j] = songs[j], songs[at]
    elif op == "join":
        if join in (None, ""): songs[at].pop("join", None)
        else: songs[at]["join"] = words(join_of(join))
    else: raise Wrong(f"'{op}' is not a change to the list")
    d["songs"] = [s["name"] if set(s) == {"name"} else s for s in songs]; d.pop("shots", None)       # raw() gives every file a list of shots; a set has none
    lib.write(path(name), yaml.dump(d, Dumper=spec._Dumper, sort_keys=False, allow_unicode=True, width=10 ** 6, default_flow_style=False))


# -- the stitch ---------------------------------------------------------------------------------------------------

def loudness(f):
    """How loud a video's sound is where it is loud (dB): the mean power of its 0.4 s blocks above -50 dB. A file with
    no sound counts as already as loud as a song."""
    if not has_sound(f): return TARGET
    a = np.frombuffer(lib.ff("-i", f, "-vn", "-ac", "1", "-ar", "8000", "-f", "f32le", "-"), dtype=np.float32)
    n = len(a) // 3200
    if not n: return TARGET
    p = (a[:n * 3200].astype(np.float64).reshape(n, 3200) ** 2).mean(1)
    loud = p[p > 1e-5]
    return float(10 * np.log10(loud.mean())) if len(loud) else TARGET


def frame(f, last, dest):
    """The first picture of a video, or its last (the last one decoded from its final half second)."""
    if last: lib.ff("-sseof", "-0.5", "-i", f, "-update", 1, dest)
    else: lib.ff("-i", f, "-frames:v", 1, dest)
    if not dest.exists(): raise Wrong(f"The {'last' if last else 'first'} picture of {f.name} could not be read")
    return dest


def bridges(name, sp, made, log=print, tick=None, m=None):
    """Film each bridge the set asks for that is not made yet. `made` is [(video file, has fades)] in the set's order.
    Returns {i: the bridge from song i to song i+1}."""
    d = lib.sets_dir() / slug(name) / "bridges"; d.mkdir(parents=True, exist_ok=True); out = {}
    todo = [i for i, s in enumerate(sp["songs"][:-1]) if s["join"][0] == "bridge"]
    if todo and m and m.get("maker"):
        log("bridges are filmed by the built-in video model, and a workflow of your own is set: crossfades instead"); return {}
    for k, i in enumerate(todo):
        a, b = made[i], made[i + 1]
        if a[1] or b[1]:
            log(f"  {sp['songs'][i]['name']} to {sp['songs'][i + 1]['name']}: a crossfade, not a bridge: {'the first' if a[1] else 'the second'} was made with its fades before it was in a set (Make set makes it again)"); continue
        fa, fb = frame(a[0], True, d / f"_{i}_a.png"), frame(b[0], False, d / f"_{i}_b.png")
        prompt = f"{sp['film'] + '. ' if sp['film'] else ''}{sp['songs'][i]['bridge']} One continuous shot. The sound of the room: {sp['sound']}."
        key = hashlib.sha1(json.dumps([hashlib.sha1(fa.read_bytes()).hexdigest(), hashlib.sha1(fb.read_bytes()).hexdigest(), prompt, sp["secs"]]).encode()).hexdigest()[:12]
        f = d / f"{i}_{key}.mp4"
        if tick: tick(k, len(todo))
        if not f.exists():
            for old in d.glob(f"{i}_*.mp4"): old.unlink()
            t = time.time(); shoot.bridge(fa, fb, sp["secs"], prompt, zlib.crc32(f"{name}{i}".encode()) % 1000000, f, f"{slug(name)}_bridge{i}", **({"m": m} if m else {}))
            log(f"  bridge {i + 1}: {sp['songs'][i]['name']} to {sp['songs'][i + 1]['name']}, took {time.time() - t:.0f} s")
        out[i] = f
    return out


def has_sound(f):
    r = subprocess.run([lib.tool("ffprobe"), "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(f)], capture_output=True, text=True, **lib.QUIET)
    return bool(r.stdout.strip())


def stitch(name, parts, bridged=None, log=print):
    """One long video from the finished videos `parts` ([(path, join into the next, has fades)]) and the bridges
    between them ({i: path}). Each song is brought to one loudness, each bridge's room sound to a quiet one; a cut onto
    or off a bridge is a hard cut on matching pictures, so picture and sound never drift apart. Returns (path, seconds,
    the second each song starts at: the chapters)."""
    bridged = bridged or {}; items = []; song_at = []                    # (path, kind, has fades, join into the next); the item each song is
    for i, (f, j, fades) in enumerate(parts):
        song_at.append(len(items)); items.append((f, "song", fades, ("cut", 0.0) if i in bridged else j if i < len(parts) - 1 else None))
        if i in bridged: items.append((bridged[i], "bridge", False, ("cut", 0.0)))
    n, ins, chain, lens = len(items), [], [], []
    for i, (f, kind, fades, j) in enumerate(items):
        before = items[i - 1] if i else None
        secs = lib.seconds(f); gap = j[1] if j and j[0] == "fade" else 0.0; t = secs + gap
        g = max(-24.0, min(12.0, (TARGET if kind == "song" else ROOM) - loudness(f)))
        vf, af = [], []
        if kind == "bridge": af += ["afade=t=in:d=0.4", f"afade=t=out:st={secs - 0.8:.3f}:d=0.8"]
        elif not fades:                                                  # a song of a set: the join gives it the edges it needs
            into, outof = (before[3] if before else None), j
            if before is None or (into and into[0] == "fade" and into[1] > 0): vf.append("fade=t=in:d=1.0"); af.append("afade=t=in:d=1.0")
            elif before[1] == "bridge": af.append("afade=t=in:d=0.25")
            if outof is None: vf.append(f"fade=t=out:st={secs - 2.5:.3f}:d=2.5"); af.append(f"afade=t=out:st={secs - 2.5:.3f}:d=2.5")
            elif outof[0] == "fade" and outof[1] > 0: vf.append(f"fade=t=out:st={secs - 1.5:.3f}:d=1.5"); af.append(f"afade=t=out:st={secs - 1.5:.3f}:d=1.5")
            elif i + 1 < n and items[i + 1][1] == "bridge": af.append(f"afade=t=out:st={secs - 0.8:.3f}:d=0.8")
        log(f"  {f.stem}: {secs:.1f} s, {g:+.1f} dB" + (f", then {gap:g} s of silence" if gap else ""))
        k = ins.count("-i"); ins += ["-i", f]; lens.append(t)
        chain.append(f"[{k}:v]fps={shoot.FPS},scale={shoot.W}:{shoot.H},setsar=1,format=yuv420p,setpts=PTS-STARTPTS{''.join(',' + x for x in vf)},tpad=stop_mode=add:stop_duration={gap + 1:.3f},trim=duration={t:.3f}[v{i}]")
        if has_sound(f): a = f"[{k}:a]"
        else: ins += ["-f", "lavfi", "-t", f"{t:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]; a = f"[{k + 1}:a]"      # a stand-in with no sound: silence
        chain.append(f"{a}aresample=48000,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS,volume={g:.2f}dB{''.join(',' + x for x in af)},apad,atrim=duration={t:.3f}[a{i}]")
    cv, ca, length, starts = "v0", "a0", lens[0], [0.0]
    for i in range(1, n):
        prev = items[i - 1]; j = prev[3]; starts.append(length)
        if j and j[0] == "crossfade" and min(length, lens[i]) > XF * 2:
            faded = prev[2] or items[i][2]; d = XF if faded else XF2; starts[-1] = length - d
            c1, c2 = ("nofade" if prev[2] else "tri"), ("nofade" if items[i][2] else "tri")
            chain.append(f"[{cv}][v{i}]xfade=transition=fade:duration={d}:offset={length - d:.3f}[xv{i}]")
            chain.append(f"[{ca}][a{i}]acrossfade=d={d}:c1={c1}:c2={c2}[xa{i}]")
            length += lens[i] - d
        else:
            chain.append(f"[{cv}][{ca}][v{i}][a{i}]concat=n=2:v=1:a=1[xv{i}][xa{i}]"); length += lens[i]
        cv, ca = f"xv{i}", f"xa{i}"
    chain.append(f"[{ca}]alimiter=limit=0.95:level=false[aout]")
    d = lib.sets_dir() / slug(name); out = d / f"{slug(name)}.mp4"; tmp = d / f".{slug(name)}.making.mp4"
    log(f"stitching {len(parts)} songs and {len(bridged)} bridges, {length / 60:.1f} min")
    lib.ff(*ins, "-filter_complex", ";".join(chain), "-map", f"[{cv}]", "-map", "[aout]", "-c:v", "libx264", "-crf", 18, "-preset", "veryfast",
           "-pix_fmt", "yuv420p", "-r", shoot.FPS, "-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart", tmp)
    return lib.publish(tmp, out), length, [starts[k] for k in song_at]
