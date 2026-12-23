"""captions.py: the lyrics on screen, timed by what was heard (plan.align gives every line a start and an end).
Written beside the video as <slug>.srt (to download, or to load in a player) and <slug>.vtt (the page's player), put
into the .mp4 as a subtitle track a player can switch on, and burned into the picture when the file says so."""
MODES = ("off", "on", "burned")      # captions: off = none; on (the default) = a track to switch on; burned = always in the picture
LEAD, HOLD = 0.2, 1.2                 # seconds a line shows before its first word, and stays after its last


def cues(lines, dur):
    """[(start, end, text)]: each sung line from just before its first word until just after its last, or until the
    next line begins. A line the recogniser never heard (no time of its own) is left out rather than flashed."""
    out, heard = [], [l for l in lines if l.get("end", 0) > l.get("start", 0)]
    for i, l in enumerate(heard):
        a = max(0.0, l["start"] - LEAD); b = min(l["end"] + HOLD, dur)
        if i + 1 < len(heard): b = min(b, heard[i + 1]["start"] - LEAD - 0.05)
        if b - a >= 0.3: out.append((a, b, " ".join(str(l["text"]).split())))
    return out


def _t(s, sep):
    ms = int(round(s * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); sec, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{sec:02d}{sep}{ms:03d}"


def srt(cs):
    return "".join(f"{i}\n{_t(a, ',')} --> {_t(b, ',')}\n{t}\n\n" for i, (a, b, t) in enumerate(cs, 1))


def vtt(cs):
    return "WEBVTT\n\n" + "".join(f"{_t(a, '.')} --> {_t(b, '.')}\n{t}\n\n" for a, b, t in cs)


def burnable():
    """Whether this ffmpeg can draw subtitles into the picture (it needs libass)."""
    from plugins.musicvideo.engine import lib
    import subprocess
    try: return " subtitles " in subprocess.run([lib.tool("ffmpeg"), "-hide_banner", "-filters"], capture_output=True, text=True, timeout=20, **lib.QUIET).stdout
    except Exception: return False


def env():
    """The environment ffmpeg draws subtitles in: on Windows, the plugin env's fontconfig file named, as conda would on
    activation (without it libass may find no fonts). None: ffmpeg's own, as it is."""
    import os, sys
    from plugins.musicvideo.engine import lib
    py = lib.env_python()
    conf = py.parent / "Library" / "etc" / "fonts" / "fonts.conf" if py and sys.platform == "win32" else None
    return {**os.environ, "FONTCONFIG_FILE": str(conf)} if conf and conf.exists() else None


def filter_path(p):
    """A path as ffmpeg's subtitles filter reads it: forward slashes, the drive's colon and quotes escaped (Windows)."""
    return str(p).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


STYLE = "FontName=Arial,FontSize=20,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=1,MarginV=36"
