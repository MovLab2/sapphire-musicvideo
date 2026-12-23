"""shoot.py: the picture. Each stretch of the plan is made by LTX-2.5 in ComfyUI to its stretch of the song, so the
lips follow the voice; then the stretches are laid end to end, the cutaways laid over, and the song put under it all.

A stretch starts from a still. With `prev` it carries straight on from the stretch before instead: that stretch's last
9 frames are given as this one's first 9, so pose, mouth and motion run through the join, and the 8 doubled frames are
dropped when the two are laid together. Two passes, as ComfyUI's own LTX-2.5 template: half size, LTX's latent
upscaler, a 3-step refine (one pass left her face too small to hold in a wide shot).
A stretch is made again only when something it depends on changed: its words, its still, its place in the song, or the
stretch it carries on from.

A person may name a video workflow of their own in the plugin's settings instead (maker()). It is run through the
ComfyUI plugin with the still as its picture. It is not given the song and cannot carry a take on, so nobody's lips
follow the words and every take starts from a still and is as long as that workflow's own clip: a video cut to the
song, not sung."""
import hashlib, json, math, os, re, time, zlib
from . import captions, comfy, lib, stills
from .comfy import L

FPS, LAP, W, H = 24, 8, 1280, 704
NEG = "pc game, console game, video game, cartoon, childish, ugly"
ROLES = {                                          # each file the graph loads: its folder, and the names it may have there (best first; the first is the one Setup fetches)
    "unet": ("diffusion_models", ["ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors", "ltx-2.5-22b-distilled-transformer-nvfp4.safetensors",
                                  "ltx-2.5-22b-distilled-transformer-bf16.safetensors"]),
    "vvae": ("vae", ["ltx-2.5-video-vae-bf16.safetensors"]),
    "avae": ("vae", ["ltx-2.5-audio-vae-bf16.safetensors"]),
    "clip": ("text_encoders", ["gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors", "gemma4-12b-with-proj-ltx-2.5-bf16.safetensors"]),
    "up": ("latent_upscale_models", ["ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors"])}
MODELS = [(folder, names[0]) for folder, names in ROLES.values()]
BUILT_IN = {"maker": "", "lips": True, "carry": True, "clip": 12.0, "note": ""}


def models(listed=None):
    """The LTX-2.5 files ComfyUI has, by role: the names its loaders take. A file a person already has under one of the
    names in ROLES, in any subfolder, is used as it is and never fetched again."""
    out = {}
    for role, (folder, names) in ROLES.items():
        out[role] = comfy.find(folder, names, None if listed is None else listed(folder))
        if not out[role]: raise lib.Wrong(f"ComfyUI has no LTX-2.5 {role} in models/{folder} (a file named {names[0]}): {comfy.get_it()}")
    return out
ff = lib.ff
FADE_IN, FADE_OUT = 1.0, 2.5                 # seconds the finished video fades in from black and out to black


NEED = ((23, {12: 23, 8: 23, 5: 13}), (15, {12: 33, 8: 30, 5: 23}), (11, {8: 35, 5: 27}), (0, {5: 27}))


def span(vram, ram):
    """Seconds of picture the built-in model films in one go on this card (GB) and computer (GB of memory). Measured
    2026-12-01 on a 5090 held down to each size, ComfyUI's own memory in GB, `NEED`: a smaller card leaves more of the
    model in the computer's memory, and a longer stretch needs more of both (12 GB ran out of card at 12 s). The longest
    that fits in the card and in the memory less 8 GB (the system, a browser, Sapphire) is used: a computer that runs
    short pages to disk and every take crawls. Speed per second of video is the same at every length."""
    if not vram: return BUILT_IN["clip"]
    need = next(n for least, n in NEED if vram >= least)
    return float(next((x for x in (12, 8, 5) if x in need and need[x] <= (ram or 999) - 8), 5))


def room():
    """(GB on ComfyUI's card, GB of memory in ComfyUI's computer), or (0, 0) when it does not answer."""
    try:
        st = comfy.client()[0].stats(); dev = (st.get("devices") or [{}])[0]
        return dev.get("vram_total", 0) / 2 ** 30, st["system"].get("ram_total", 0) / 2 ** 30
    except Exception:
        return 0, 0


def _is_synced_ltx25(graph):
    # Detect the LTX 2.5 I2V audio-latent workflow by its key nodes.
    return isinstance(graph, dict) and "168:98" in graph and "168:164:22" in graph and "168:166:113" in graph


def maker():
    """Who films the takes, and what it can do: {'maker', 'lips', 'carry', 'clip' (seconds it makes in one go), 'note'}."""
    s = lib.settings(); name = str(s.get("video_workflow") or "").strip()
    if not name:
        vram, ram = room(); clip = span(vram, ram)
        note = "" if clip >= BUILT_IN["clip"] else f"On a {vram:.0f} GB card in a computer with {ram:.0f} GB of memory, takes are filmed {clip:.0f} seconds at a time (each carried on from the last), so the computer never runs out of memory."
        return {**BUILT_IN, "clip": clip, "note": note}
    cfm = comfy.cf()
    if os.path.isabs(name) and os.path.isfile(name):
        wname, path = os.path.splitext(os.path.basename(name))[0], name
        graph, meta = cfm.read(path)
    else:
        wname, path = cfm.pick(name); graph, meta = cfm.read(path)
    synced = _is_synced_ltx25(graph)
    if not synced and cfm.kind(graph) != "video": raise lib.Wrong(f"The workflow '{wname}' picked for video does not make a video")
    if not synced and not cfm.image_slots(graph, meta): raise lib.Wrong(f"The video workflow '{wname}' takes no picture, so nothing would tie a clip to her. Pick one that starts from a picture")
    ctl = {re.sub(r"[^a-z]", "", str(c.get("name", "")).lower()): c for c in cfm.controls(graph, meta) if not c.get("off")}
    fps = next((float(ctl[k]["value"]) for k in ("framerate", "fps") if k in ctl and ctl[k].get("value")), 24.0)
    length = next(((ctl[k], k in ("frames", "length")) for k in ("duration", "seconds", "frames", "length") if k in ctl and ctl[k].get("value")), None)
    ownsec = float(length[0]["value"]) / (fps if length[1] else 1.0) if length else 0.0
    try: asked = float(s.get("video_clip_seconds") or 0)
    except (TypeError, ValueError): asked = 0.0
    if synced:
        clip = min(max(asked or 30.0, 2.0), 60.0)
        return {"maker": f"own:{wname}", "synced": True, "key": f"own:{wname}:{hashlib.sha1(open(path, 'rb').read()).hexdigest()[:10]}", "path": str(path), "lips": True, "carry": False, "clip": math.floor(clip * 3) / 3, "fps": fps,
                "note": f"The video workflow '{wname}' is used in synced audio-latent mode (one still per take, audio drives motion)."}
    clip = min(max(asked or ownsec or 5.0, 2.0), 30.0)
    return {"maker": f"own:{wname}", "key": f"own:{wname}:{hashlib.sha1(open(path, 'rb').read()).hexdigest()[:10]}", "path": str(path), "lips": False, "carry": False, "clip": math.floor(clip * 3) / 3, "fps": fps,
            "length": length and {"name": length[0]["name"], "frames": length[1], "min": length[0].get("min"), "max": length[0].get("max"), "whole": length[0].get("whole")},
            "note": f"The video workflow '{wname}' is not given the song: nobody's lips follow the words, and every take starts from a still and runs {clip:.0f} seconds at most."}


def own_synced(m, name, song, start, secs, prompt, still, dest, seed=10000):
    """One clip using an LTX 2.5 I2V audio-latent workflow (audio-synced)."""
    import os, shutil, subprocess as sp
    graph = json.loads(open(m["path"], "r", encoding="utf-8").read())
    tag = f"mvms_{os.path.basename(str(dest)).replace('.','_')}_{int(time.time()*1000)%100000}"
    work = dest.parent
    seg = work / f"{name}.seg.wav"
    src = work / f"{name}.src.mp4"
    img_name = f"{tag}_still.png"
    src_name = f"{tag}_src.mp4"

    # audio segment for this take
    sp.check_call([lib.tool("ffmpeg"),"-y","-v","error","-ss",str(max(0,start)),"-t",str(secs),"-i",str(song),"-ar","48000","-ac","2",str(seg)])
    # source mp4 (still + segment audio) for workflow audio loader nodes
    sp.check_call([lib.tool("ffmpeg"),"-y","-v","error","-loop","1","-framerate","25","-i",str(still),"-i",str(seg),
                   "-c:v","libx264","-tune","stillimage","-pix_fmt","yuv420p","-r","25","-c:a","aac","-b:a","192k","-shortest",str(src)])

    # upload inputs
    comfy.upload(still.read_bytes(), img_name, "image/png")
    comfy.upload(src.read_bytes(), src_name, "video/mp4")

    def set_in(node, key, value):
        if node in graph and isinstance(graph[node].get("inputs"), dict):
            graph[node]["inputs"][key] = value

    # I2V mode (critical: index=1)
    set_in("168:98", "choice", "I2V (first frame)")
    set_in("168:98", "index", 1)
    # prompt/length/seed/size
    set_in("168:102", "value", prompt)
    set_in("168:103", "value", float(secs))
    set_in("168:104", "value", int(seed))
    set_in("168:42", "aspect_ratio", "16:9 (Widescreen)")
    set_in("168:42", "megapixels", 0.9)
    # images
    set_in("1", "image", img_name)
    set_in("43", "image", img_name)
    # source media for audio/video loader nodes
    set_in("89", "file", src_name)
    set_in("130", "file", src_name)
    # audio-latent wiring (critical)
    set_in("168:164:22", "audio_latent", ["168:166:113", 0])
    set_in("168:164:41", "audio", ["168:166:110", 0])
    # output prefix
    set_in("2", "filename_prefix", f"video/mvm_{tag}")
    try:
        dbg = {
            "name": name, "song": str(song), "start": start, "secs": secs, "seed": seed,
            "still": str(still), "still_bytes": len(still.read_bytes()), "still_sha1": hashlib.sha1(still.read_bytes()).hexdigest(),
            "img_name": img_name, "src_name": src_name, "prompt": prompt, "maker": m.get("maker"), "path": m.get("path"),
            "time": time.time(),
        }
        lib.write_json(work / f"{name}.debug.json", dbg)
    except Exception:
        pass

    got = [x for x in comfy.run(graph, video=True) if x.get("kind") in ("video", "file")]
    if not got:
        raise RuntimeError(f"The synced workflow '{m.get('maker','')}' saved no video")
    comfy.fetch(got[0], dest)
    try: seg.unlink()
    except Exception: pass
    try: src.unlink()
    except Exception: pass


def own(m, name, secs, prompt, still, seed, dest):
    """One clip from a person's own video workflow, started from the still. Its length is set where the workflow lets it be."""
    cfm = comfy.cf(); c, _ = comfy.client(); graph, meta = cfm.read(m["path"]); wname = m["maker"][4:]; extras = None
    if m["length"]:
        want = secs * m["fps"] + 1 if m["length"]["frames"] else secs
        lo, hi = m["length"]["min"], m["length"]["max"]
        if m["length"]["whole"] or m["length"]["frames"]: want = math.ceil(want)
        if lo is not None: want = max(want, lo)
        if hi is not None: want = min(want, hi)
        extras = {m["length"]["name"]: want}
    with open(still, "rb") as f: pic = f.read()
    run, _, _ = cfm.plan(c, graph, meta, wname, prompt, seed, None, extras, [pic])
    got = [x for x in comfy.run(run, video=True) if x["kind"] in ("video", "file")]
    if not got: raise RuntimeError(f"The workflow '{wname}' saved no video")
    comfy.fetch(got[0], dest)


def stretch(sp, name, song, start, secs, prompt, still=None, prev=None, mute=False, lead=0.0, again=False, m=BUILT_IN, token="", end=None):
    """Make the stretch `name`: `secs` of picture from `start` in the song. Returns (its facts, True if it was made now).
    `end`, a picture: the stretch ends on it (a loop's last stretch ends on the still its take began from), held as
    a guide at the last frame in both passes, as bridge() holds both ends.
    Facts: raw = the video file, skip = frames at its head that are not its own (the overlap or the lead), keep = its own frames.
    `again` films it anew, once per `token` (the job's): a job taken up again after a restart does not film it twice."""
    d = sp["work"] / "shots"; d.mkdir(parents=True, exist_ok=True); note, tag = d / f"{name}.json", f"{sp['slug']}_{name}"
    before = lib.read_json(d / f"{prev}.json") if prev else None
    fix = bool(prev) and not m["maker"] and lib.settings().get("repair_carry") is True      # the carried frames mended first (experimental)
    key = hashlib.sha1(json.dumps([round(start, 4), secs, prompt, still and hashlib.sha1(still.read_bytes()).hexdigest(), before and before.get("made"), mute, lead,
                                   song.name, song.stat().st_size, m.get("key", m["maker"])] + ([hashlib.sha1(end.read_bytes()).hexdigest()] if end else []) + (["mend"] if fix else [])).encode()).hexdigest()
    old = lib.read_json(note); redo = bool(again)
    # Keep seed stable by default so redo matches the original/fresh render.
    # (If variation is needed later, add an explicit "new seed" redo option.)
    turn = 0
    if (not redo) and old.get("key") == key and old.get("raw") and (d / old["raw"]).exists(): return old, False
    keep = round(secs * FPS); lap = LAP if prev else round(lead * FPS); frames = lap + keep + 1; asked = token if redo else old.get("redo", "")
    if m["maker"]:
        t = time.time()
        # Stable seed so redo matches original/fresh render.
        base_seed = zlib.crc32(name.encode()) % 1000000
        if m.get("synced"):
            own_synced(m, name, song, start, secs, prompt, still, d / f"{name}.raw.mp4", seed=base_seed)
        else:
            own(m, name, secs, prompt, still, base_seed, d / f"{name}.raw.mp4")
        out = {"name": name, "start": start, "secs": secs, "skip": 0, "keep": keep, "key": key, "turn": turn, "redo": asked, "raw": f"{name}.raw.mp4", "tail": [],
               "took": round(time.time() - t), "made": time.time()}
        lib.write_json(note, out); return out, True
    assert keep % 8 == 0 and lap % 8 == 0 and frames <= 305, (name, secs, lead)
    fm = m.get("files") or models()
    g = {
        "unet": {"class_type": "UNETLoader", "inputs": {"unet_name": fm["unet"], "weight_dtype": "default"}},
        "vvae": {"class_type": "VAELoader", "inputs": {"vae_name": fm["vvae"]}},
        "avae": {"class_type": "VAELoader", "inputs": {"vae_name": fm["avae"]}},
        "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": fm["clip"], "type": "ltxv", "device": "default"}},
        "up": {"class_type": "LatentUpscaleModelLoader", "inputs": {"model_name": fm["up"]}},
        "pos": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": L("clip")}},
        "neg": {"class_type": "CLIPTextEncode", "inputs": {"text": NEG, "clip": L("clip")}},
        "cond": {"class_type": "LTXVConditioning", "inputs": {"frame_rate": FPS, "positive": L("pos"), "negative": L("neg")}},
        "euler": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler_ancestral"}},
        "empty": {"class_type": "EmptyLTXVLatentVideo", "inputs": {"width": W // 2, "height": H // 2, "length": frames, "batch_size": 1}},
        "n1": {"class_type": "RandomNoise", "inputs": {"noise_seed": zlib.crc32(name.encode()) % 1000000 + turn}},
        "s1": {"class_type": "ManualSigmas", "inputs": {"sigmas": "1.0, 0.99375, 0.9875, 0.98125, 0.975, 0.909375, 0.725, 0.421875, 0.0"}},
        "n2": {"class_type": "RandomNoise", "inputs": {"noise_seed": 42}},
        "s2": {"class_type": "ManualSigmas", "inputs": {"sigmas": "0.85, 0.7250, 0.4219, 0.0"}}}
    if mute:                                                       # no song for the model, so nobody's lips follow the voice; the sound it makes is thrown away
        g["a4"] = {"class_type": "LTXVEmptyLatentAudio", "inputs": {"frames_number": frames, "frame_rate": FPS, "batch_size": 1, "audio_vae": L("avae")}}
    else:                                                          # this stretch of the song, given whole and kept as it is
        wav = d / f"{name}.wav"; ff("-ss", f"{start - lap / FPS:.4f}", "-t", f"{frames / FPS:.4f}", "-i", song, "-ar", 48000, "-ac", 2, wav)
        g["a1"] = {"class_type": "LoadAudio", "inputs": {"audio": comfy.upload(wav, f"mvm_{tag}.wav", "audio/wav")}}
        g["a2"] = {"class_type": "LTXVAudioVAEEncode", "inputs": {"audio": L("a1"), "audio_vae": L("avae")}}
        g["a3"] = {"class_type": "SolidMask", "inputs": {"value": 0.0, "width": W, "height": H}}
        g["a4"] = {"class_type": "SetLatentNoiseMask", "inputs": {"samples": L("a2"), "mask": L("a3")}}
        wav.unlink()
    sample = lambda n, guide, lat, noise, sig: (
        g.update({f"av{n}": {"class_type": "LTXVConcatAVLatent", "inputs": {"video_latent": lat, "audio_latent": L("a4")}},
                  f"k{n}": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": L(noise), "guider": L(guide), "sampler": L("euler"), "sigmas": L(sig), "latent_image": L(f"av{n}")}},
                  f"sep{n}": {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": L(f"k{n}")}}}))
    guider = lambda cond: {"class_type": "LTXVDualCFGGuider", "inputs": {"video_cfg": 1.0, "audio_cfg": 1.0, "model": L("unet"), "positive": L(cond), "negative": L(cond, 1)}}
    upsample = lambda src: {"class_type": "LTXVLatentUpsampler", "inputs": {"samples": src, "upscale_model": L("up"), "vae": L("vvae")}}
    picture = lambda k, f: g.update({f"{k}img": {"class_type": "LoadImage", "inputs": {"image": comfy.upload(f, f"mvm_{tag}{'_' + k if k else ''}.png", "image/png")}},
                                     f"{k}fit": {"class_type": "ResizeImageMaskNode", "inputs": {"resize_type": "scale dimensions", "resize_type.width": W, "resize_type.height": H,
                                                                                               "resize_type.crop": "center", "scale_method": "lanczos", "input": L(f"{k}img")}},
                                     f"{k}pre": {"class_type": "LTXVPreprocess", "inputs": {"img_compression": 18, "image": L(f"{k}fit")}}})
    at = lambda src, img, idx: {"class_type": "LTXVAddGuide", "inputs": {"positive": L(src), "negative": L(src, 1), "vae": L("vvae"), "latent": L(src, 2), "image": L(img), "frame_idx": idx, "strength": 1.0}}
    cropped = lambda n, src: {"class_type": "LTXVCropGuides", "inputs": {"positive": L(src), "negative": L(src, 1), "latent": L(f"sep{n}")}}
    if end: picture("e", end)
    if prev:                                                       # carry on: the tail of the stretch before is the head of this one, in both passes
        tail = [d / f for f in before.get("tail") or []]
        if len(tail) != LAP + 1 or not all(f.exists() for f in tail): raise lib.Wrong(f"The last frames of '{prev}' are gone, so '{name}' cannot carry on from it. Film that shot again.")
        ref = (before.get("ref") or tones(tail)) if fix else None
        for i, f in enumerate(tail):
            g[f"t{i}"] = {"class_type": "LoadImage", "inputs": {"image": comfy.upload(mend(f, ref) if fix else f, f"mvm_{sp['slug']}_{f.name}", "image/png")}}
            if i: g[f"b{i}"] = {"class_type": "ImageBatch", "inputs": {"image1": L(f"b{i - 1}") if i > 1 else L("t0"), "image2": L(f"t{i}")}}
        guide = lambda lat: {"class_type": "LTXVAddGuide", "inputs": {"positive": L("cond"), "negative": L("cond", 1), "vae": L("vvae"), "latent": lat, "image": L(f"b{LAP}"), "frame_idx": 0, "strength": 1.0}}
        for n, lat in ((1, L("empty")), (2, None)):
            if n == 2: g["x2"] = upsample(L("c1", 2)); lat = L("x2")
            g[f"g{n}"] = guide(lat); src = f"g{n}"
            if end: g[f"e{n}"] = at(src, "epre", -1); src = f"e{n}"
            g[f"guide{n}"] = guider(src); sample(n, f"guide{n}", L(src, 2), f"n{n}", f"s{n}"); g[f"c{n}"] = cropped(n, src)
        final = L("c2", 2)
    elif end:                                                      # from the still, back to a picture (a loop: the same still)
        picture("", still)
        for n, lat in ((1, L("empty")), (2, None)):
            if n == 2: g["x2"] = upsample(L("c1", 2)); lat = L("x2")
            g[f"f{n}"] = {"class_type": "LTXVAddGuide", "inputs": {"positive": L("cond"), "negative": L("cond", 1), "vae": L("vvae"), "latent": lat, "image": L("pre"), "frame_idx": 0, "strength": 1.0}}
            g[f"e{n}"] = at(f"f{n}", "epre", -1)
            g[f"guide{n}"] = guider(f"e{n}"); sample(n, f"guide{n}", L(f"e{n}", 2), f"n{n}", f"s{n}"); g[f"c{n}"] = cropped(n, f"e{n}")
        final = L("c2", 2)
    else:                                                          # from the still
        g["img"] = {"class_type": "LoadImage", "inputs": {"image": comfy.upload(still, f"mvm_{tag}.png", "image/png")}}
        g["fit"] = {"class_type": "ResizeImageMaskNode", "inputs": {"resize_type": "scale dimensions", "resize_type.width": W, "resize_type.height": H,
                                                                    "resize_type.crop": "center", "scale_method": "lanczos", "input": L("img")}}
        g["pre"] = {"class_type": "LTXVPreprocess", "inputs": {"img_compression": 18, "image": L("fit")}}
        place = lambda lat, strength: {"class_type": "LTXVImgToVideoInplace", "inputs": {"vae": L("vvae"), "image": L("pre"), "latent": lat, "strength": strength, "bypass": False}}
        g["guide"] = guider("cond")
        g["in1"] = place(L("empty"), 0.7); sample(1, "guide", L("in1"), "n1", "s1")
        g["x2"] = upsample(L("sep1"))
        g["in2"] = place(L("x2"), 1.0); sample(2, "guide", L("in2"), "n2", "s2")
        final = L("sep2")
    g["dec"] = {"class_type": "VAEDecodeTiled", "inputs": {"tile_size": 512, "overlap": 128, "temporal_size": 64, "temporal_overlap": 16, "samples": final, "vae": L("vvae")}}
    g["vid"] = {"class_type": "CreateVideo", "inputs": {"fps": FPS, "bit_depth": 8, "color_space": "sRGB", "chroma_subsampling": "auto", "codec": "none", "images": L("dec")}}
    g["save"] = {"class_type": "SaveVideo", "inputs": {"filename_prefix": f"video/mvm_{tag}", "format": "auto", "format.codec": "auto", "codec": "auto", "video": L("vid")}}
    g["tail"] = {"class_type": "ImageFromBatch", "inputs": {"image": L("dec"), "batch_index": frames - (LAP + 1), "length": LAP + 1}}   # its last 9 frames, kept exactly, for the stretch after
    g["tailsave"] = {"class_type": "SaveImage", "inputs": {"images": L("tail"), "filename_prefix": f"mvm_tail/{tag}"}}
    t = time.time(); files = comfy.run(g, video=True)
    out = {"name": name, "start": start, "secs": secs, "skip": lap, "keep": keep, "key": key, "turn": turn, "redo": asked, "raw": f"{name}.raw.mp4", "tail": []}
    for i, f in enumerate(sorted((f for f in files if f["filename"].endswith(".png")), key=lambda f: f["filename"])):      # kept here, not in ComfyUI's output folder: that one may be cleared, or on another computer
        comfy.fetch(f, d / f"{name}.tail{i}.png"); out["tail"].append(f"{name}.tail{i}.png")
    out["ref"] = (before.get("ref") or tones([d / x for x in before.get("tail") or []])) if prev else tones([d / x for x in out["tail"]])      # the colours the take began with
    comfy.fetch(next(f for f in files if f["filename"].endswith((".mp4", ".webm"))), d / out["raw"])
    out.update(took=round(time.time() - t), made=time.time()); lib.write_json(note, out)
    return out, True


BAND = 40                                          # px at the top and left the video model's VAE wears on each carry (one latent cell, 32, and a margin)


def tones(files):
    """The colours of frames away from their edges: [[mean, spread] for R, G, B], or None."""
    import numpy as np
    from PIL import Image
    inner = lambda a: a[BAND:-BAND, BAND:-BAND] if min(a.shape[:2]) > 4 * BAND else a
    px = [inner(np.asarray(Image.open(f).convert("RGB"), dtype=np.float32)).reshape(-1, 3) for f in files if f.exists()]
    if not px: return None
    a = np.concatenate(px); return [[round(float(a[:, c].mean()), 2), round(float(a[:, c].std()), 3)] for c in range(3)]


def mend(f, ref):
    """Experimental (the Filming setting): a frame a take carries on, made ready for one more pass through the VAE.
    Each pass dulls the picture a little and roughens its top and left edges (measured 2026-12-13); here its colours
    are matched back to `ref` (tones() of the take's first frames, the change held small) and the worn band is
    blended toward a blurred copy of itself. Returns PNG bytes."""
    import io
    import numpy as np
    from PIL import Image, ImageFilter
    img = Image.open(f).convert("RGB"); a = np.asarray(img, dtype=np.float32).copy(); now = tones([f])
    for c in range(3) if ref and now else ():
        k = min(max(ref[c][1] / max(now[c][1], 1.0), 0.9), 1.1); m = now[c][0]
        a[..., c] = np.clip((a[..., c] - m) * k + m + min(max(ref[c][0] - m, -15.0), 15.0), 0, 255)
    soft = np.asarray(Image.fromarray(a.astype(np.uint8)).filter(ImageFilter.GaussianBlur(6)), dtype=np.float32)
    h, w = a.shape[:2]; ramp = lambda n: np.clip((BAND - np.arange(n)) / (BAND - 24), 0, 1)       # whole in the first 24 px, gone by BAND
    wt = np.maximum(ramp(h)[:, None], ramp(w)[None, :])[..., None]
    out = io.BytesIO(); Image.fromarray((a * (1 - wt) + soft * wt).round().clip(0, 255).astype(np.uint8)).save(out, format="PNG"); return out.getvalue()


def join(d, names, out):
    """One continuous picture from the stretches named ([(name, played backwards)]), no sound. Returns its length in frames."""
    parts, total = [], 0
    for n, back in names:
        f = json.loads((d / f"{n}.json").read_text(encoding="utf-8")); part = d / f"{n}.part{'.r' if back else ''}.mp4"
        if not part.exists() or part.stat().st_mtime < (d / f["raw"]).stat().st_mtime:
            tmp = part.with_name(f".{part.name}.making.mp4")             # a Stop mid-encode must not leave a short part that looks whole
            ff("-i", d / f["raw"], "-vf", f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},tpad=stop_mode=clone:stop={f['keep']},"      # any maker's clip: this rate, this size, long enough
               f"trim=start_frame={f['skip']}:end_frame={f['skip'] + f['keep']},setpts=PTS-STARTPTS" + (",reverse" if back else ""),
               "-an", "-c:v", "libx264", "-crf", 12, "-preset", "medium", "-pix_fmt", "yuv420p", "-r", FPS, tmp)
            lib.replace(tmp, part)
        parts.append(part); total += f["keep"]
    lst = out.with_suffix(".txt"); lst.write_text("".join("file '" + p.absolute().as_posix().replace("'", "'\\''") + "'\n" for p in parts), encoding="utf-8")
    ff("-f", "concat", "-safe", 0, "-i", lst, "-c", "copy", out)
    return total


def video(sp, p, song, picks, again=(), log=print, m=BUILT_IN, tick=None, token=""):
    """Make every stretch of the plan that is not made yet, then the finished video. Returns its path.
    tick(done, of) is called as each stretch is there."""
    d, order = sp["work"] / "shots", []; of = sum(len(t["stretches"]) for t in p["takes"]) + len(p["over"]); done = 0
    for t in p["takes"]:
        prev, x, still = None, t["start"], stills.path(sp, t["still"], picks, t["alt"])
        for s in t["stretches"]:
            last = s is t["stretches"][-1]
            f, new = stretch(sp, s["name"], song, x, s["secs"], s["prompt"], still=None if prev else still, prev=prev, mute=t["mute"],
                             lead=0.0 if prev else t["lead"], again=bool({s["name"], t["name"], t["shot"]} & set(again)), m=m, token=token,
                             end=still if t.get("loop") and last and not m["maker"] else None)
            if new: log(f"  {s['name']}: {x:.2f} +{s['secs']:.2f} s, took {f['took']} s")
            order.append((s["name"], t["reverse"])); prev = s["name"]; x += s["secs"]; done += 1
            if tick: tick(done, of)
    for o in p["over"]:
        f, new = stretch(sp, o["name"], song, o["start"], o["secs"], o["prompt"], still=stills.path(sp, o["still"], picks), mute=o["mute"], again=o["name"] in again, m=m, token=token)
        if new: log(f"  {o['name']}: over {o['start']:.2f} +{o['secs']:.2f} s, took {f['took']} s")
        done += 1
        if tick: tick(done, of)
    frames = join(d, order, d / "_base.mp4"); dur = frames / FPS
    cmd, chain, last = ["-i", d / "_base.mp4"], [], "0:v"
    for k, o in enumerate(p["over"]):
        join(d, [(o["name"], False)], d / f"_over_{o['name']}.mp4"); cmd += ["-i", d / f"_over_{o['name']}.mp4"]
        a = o["start"] - 1 / 48                                    # half a frame early, so the frame at `start` is the cutaway's first and never the take beneath
        chain.append(f"[{k + 1}:v]tpad=stop_mode=clone:stop=2,setpts=PTS-STARTPTS+{a:.6f}/TB[o{k}];[{last}][o{k}]overlay=enable='between(t,{a:.6f},{a + o['secs']:.6f})':eof_action=pass[b{k}]")
        last = f"b{k}"
    fades = sp.get("fades", True)                                 # a song of a set has none: the set makes its own joins (engine/sets.py)
    mode = sp.get("captions", "on"); cs = captions.cues(p.get("lines") or [], dur) if mode != "off" else []
    subs = {x: sp["dir"] / f"{sp['slug']}.{x}" for x in ("srt", "vtt")}
    for x, f in subs.items():
        if cs: lib.write(f, (captions.srt if x == "srt" else captions.vtt)(cs))
        elif f.exists(): lib.busy(f)
    burn = bool(cs) and mode == "burned" and captions.burnable()
    if cs and mode == "burned" and not burn: log("captions: this ffmpeg cannot draw subtitles into the picture (no libass), so they are a track to switch on instead")
    chain.append(f"[{last}]" + (f"fade=t=in:st=0:d={FADE_IN},fade=t=out:st={dur - FADE_OUT:.3f}:d={FADE_OUT}" if fades else "null") + ("[v0];" if burn else "[v];")
                 + f"[{len(p['over']) + 1}:a]apad,atrim=0:{dur:.3f}" + (f",afade=t=out:st={dur - FADE_OUT:.3f}:d={FADE_OUT}" if fades else "") + "[a]")
    if burn: chain.append(f"[v0]subtitles=filename='{subs['srt'].name}':force_style='{captions.STYLE}'[v]")      # by its own name, run from its folder: no drive colon or quote in a path to escape
    track = ["-i", subs["srt"], "-map", f"{len(p['over']) + 2}:s", "-c:s", "mov_text", "-metadata:s:s:0", "title=Lyrics"] if cs and not burn else []      # a track a player can switch on
    out = sp["dir"] / f"{sp['slug']}.mp4"; tmp = out.with_name(f".{sp['slug']}.making.mp4")
    ff(*cmd, "-i", song, *track[:2], "-filter_complex", ";".join(chain), "-map", "[v]", "-map", "[a]", *track[2:], "-c:v", "libx264", "-crf", 16, "-preset", "slow", "-pix_fmt", "yuv420p",
       "-r", FPS, "-c:a", "aac", "-b:a", "320k", tmp, **({"cwd": sp["dir"], "env": captions.env()} if burn else {}))
    out = lib.publish(tmp, out)                                     # the video before this one stays whole until the new one is
    lib.write_json(sp["dir"] / "made_plan.json", {**{k: p.get(k) for k in ("takes", "over", "end")}, "fades": fades})      # the timing this video was made with, for the page's clips
    log(f"video: {dur:.2f} s, {len(order)} stretches in {len(p['takes'])} takes, {len(p['over'])} laid over")
    return out


def bridge(first, last, secs, prompt, seed, dest, tag, m=BUILT_IN):
    """`secs` of picture from the picture `first` to the picture `last` (the end of one song and the start of the next),
    with the sound the model makes for it kept: the room between two songs. Written to `dest`."""
    frames = round(secs * FPS) // 8 * 8 + 1; fm = m.get("files") or models()
    g = {
        "unet": {"class_type": "UNETLoader", "inputs": {"unet_name": fm["unet"], "weight_dtype": "default"}},
        "vvae": {"class_type": "VAELoader", "inputs": {"vae_name": fm["vvae"]}},
        "avae": {"class_type": "VAELoader", "inputs": {"vae_name": fm["avae"]}},
        "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": fm["clip"], "type": "ltxv", "device": "default"}},
        "up": {"class_type": "LatentUpscaleModelLoader", "inputs": {"model_name": fm["up"]}},
        "pos": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": L("clip")}},
        "neg": {"class_type": "CLIPTextEncode", "inputs": {"text": NEG, "clip": L("clip")}},
        "cond": {"class_type": "LTXVConditioning", "inputs": {"frame_rate": FPS, "positive": L("pos"), "negative": L("neg")}},
        "euler": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler_ancestral"}},
        "empty": {"class_type": "EmptyLTXVLatentVideo", "inputs": {"width": W // 2, "height": H // 2, "length": frames, "batch_size": 1}},
        "n1": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
        "s1": {"class_type": "ManualSigmas", "inputs": {"sigmas": "1.0, 0.99375, 0.9875, 0.98125, 0.975, 0.909375, 0.725, 0.421875, 0.0"}},
        "n2": {"class_type": "RandomNoise", "inputs": {"noise_seed": 42}},
        "s2": {"class_type": "ManualSigmas", "inputs": {"sigmas": "0.85, 0.7250, 0.4219, 0.0"}},
        "a4": {"class_type": "LTXVEmptyLatentAudio", "inputs": {"frames_number": frames, "frame_rate": FPS, "batch_size": 1, "audio_vae": L("avae")}}}
    for k, f in (("A", first), ("B", last)):
        g[f"img{k}"] = {"class_type": "LoadImage", "inputs": {"image": comfy.upload(f, f"mvm_{tag}_{k}.png", "image/png")}}
        g[f"fit{k}"] = {"class_type": "ResizeImageMaskNode", "inputs": {"resize_type": "scale dimensions", "resize_type.width": W, "resize_type.height": H,
                                                                      "resize_type.crop": "center", "scale_method": "lanczos", "input": L(f"img{k}")}}
        g[f"pre{k}"] = {"class_type": "LTXVPreprocess", "inputs": {"img_compression": 18, "image": L(f"fit{k}")}}
    for n, lat, snd in ((1, L("empty"), L("a4")), (2, None, L("sep1", 1))):      # both ends held in both passes; the second refines the first's sound too
        if n == 2: g["x2"] = {"class_type": "LTXVLatentUpsampler", "inputs": {"samples": L("c1", 2), "upscale_model": L("up"), "vae": L("vvae")}}; lat = L("x2")
        g[f"g{n}a"] = {"class_type": "LTXVAddGuide", "inputs": {"positive": L("cond"), "negative": L("cond", 1), "vae": L("vvae"), "latent": lat, "image": L("preA"), "frame_idx": 0, "strength": 1.0}}
        g[f"g{n}b"] = {"class_type": "LTXVAddGuide", "inputs": {"positive": L(f"g{n}a"), "negative": L(f"g{n}a", 1), "vae": L("vvae"), "latent": L(f"g{n}a", 2), "image": L("preB"), "frame_idx": -1, "strength": 1.0}}
        g[f"gd{n}"] = {"class_type": "LTXVDualCFGGuider", "inputs": {"video_cfg": 1.0, "audio_cfg": 1.0, "model": L("unet"), "positive": L(f"g{n}b"), "negative": L(f"g{n}b", 1)}}
        g[f"av{n}"] = {"class_type": "LTXVConcatAVLatent", "inputs": {"video_latent": L(f"g{n}b", 2), "audio_latent": snd}}
        g[f"k{n}"] = {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": L(f"n{n}"), "guider": L(f"gd{n}"), "sampler": L("euler"), "sigmas": L(f"s{n}"), "latent_image": L(f"av{n}")}}
        g[f"sep{n}"] = {"class_type": "LTXVSeparateAVLatent", "inputs": {"av_latent": L(f"k{n}")}}
        g[f"c{n}"] = {"class_type": "LTXVCropGuides", "inputs": {"positive": L(f"g{n}b"), "negative": L(f"g{n}b", 1), "latent": L(f"sep{n}")}}
    g["dec"] = {"class_type": "VAEDecodeTiled", "inputs": {"tile_size": 512, "overlap": 128, "temporal_size": 64, "temporal_overlap": 16, "samples": L("c2", 2), "vae": L("vvae")}}
    g["snd"] = {"class_type": "LTXVAudioVAEDecode", "inputs": {"samples": L("sep2", 1), "audio_vae": L("avae")}}
    g["vid"] = {"class_type": "CreateVideo", "inputs": {"fps": FPS, "images": L("dec"), "audio": L("snd")}}
    g["save"] = {"class_type": "SaveVideo", "inputs": {"filename_prefix": f"video/mvm_{tag}", "format": "auto", "format.codec": "auto", "codec": "auto", "video": L("vid")}}
    files = comfy.run(g, video=True)
    comfy.fetch(next(f for f in files if f["filename"].endswith((".mp4", ".webm"))), dest)
    return dest

