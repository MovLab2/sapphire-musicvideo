# Sapphire Music Video Plugin — Bug Report

**Original (untouched):** `C:\Users\mosas.ASUS-GAMING\sapphire\user\plugins\musicvideo`
**Revised copy (fixes applied here):** `D:\Downloads\musicvideo_revised_review`

Line numbers refer to the **original** files. All 21 Python files in the revised copy pass `python -m py_compile`. The only files changed in the revised copy are: `engine/shoot.py`, `engine/stills.py`, `engine/plan.py`, `jobs.py`, `app/index.js`.

---

## Fixed in the revised copy

### 1. `engine/shoot.py:116, 118` — bare `"ffmpeg"` in `own_synced()` (HIGH)
**Problem:** The two `sp.check_call(["ffmpeg", ...])` calls in the `own_synced` path use the bare executable name, while the rest of the codebase resolves ffmpeg through `lib.tool("ffmpeg")`, which first checks the plugin-configured environment and falls back to PATH.
**Impact:** On installs where ffmpeg/ffprobe are provided via the plugin env but are **not** on the system PATH (a supported setup — `lib.tool()` exists precisely for this), syncing your own audio/video to a still crashes with `FileNotFoundError: 'ffmpeg'` mid-render, after all the expensive still/song work is done.
**Fix applied:** Both calls now use `lib.tool("ffmpeg")`.

### 2. `jobs.py:661` and `jobs.py:731` — `"fill"` dropped from the job record (HIGH)
**Problem:** `_run` saves the job dict as `job={k: job.get(k) for k in ("upto","stills","shots","chat","id","set","ears")}` and `resume()` re-inserts the same tuple — but the queue item's `"fill"` key (the auto-fill spec used by the lyrics/first-stage flow, checked at `jobs.py:825` via `job.get("fill")`) is in neither tuple.
**Impact:** A running job that was started with `fill` silently loses it on daemon restart/shutdown-resume: `_write_rest` never runs, so the auto-filled content (e.g. generated song metadata fill) is never written, with no error shown.
**Fix applied:** Added `("fill", None)` to the `resume()` defaults and `"fill"` to the saved-job key tuple.

### 3. `engine/stills.py:102` — `drafts()` crashes on any stray `<name>-*.png` (MEDIUM)
**Problem:** `sorted(d.glob(f"{name}-*.png"), key=lambda p: int(p.stem.rsplit("-", 1)[1]))` assumes every match ends in an integer. A stray file (e.g. `shot1-backup.png`, `shot1-orig.png`, or a partial download like `shot1-2.png.tmp` renamed) raises `ValueError`.
**Impact:** The exception propagates to `describe.py:72,77` and `jobs.py:1212` (`view()`), so the stills list and the whole video detail view 500 instead of showing the video — one stray file in the work directory breaks the page.
**Fix applied:** `drafts()` now filters to matches whose suffix is all digits. This also makes `describe.py:72,77` and `jobs.py:1212` safe with no edits to those files (they consume `drafts()` output).

### 4. `engine/shoot.py:196` — `before["made"]` KeyError on old cache notes (MEDIUM)
**Problem:** The stretch cache key builds `before and before["made"]`. Notes written by older versions (or hand-edited/truncated notes) may lack the `"made"` entry.
**Impact:** `KeyError` inside cache-key computation → the shot render fails instead of falling through to a fresh render. A corrupt/old `.json` note can wedge a shot permanently until manually deleted.
**Fix applied:** `before.get("made")`.

### 5. `engine/shoot.py:202` — `old["raw"]` KeyError on cache reuse check (MEDIUM)
**Problem:** `if (not redo) and old.get("key") == key and (d / old["raw"]).exists()` reads `old["raw"]` unguarded; old/partial notes may lack `"raw"`. (Note: a plain `.get("raw","")` would be wrong — `d / ""` is the directory itself and `.exists()` is True — so the guard must be `and old.get("raw") and ...`.)
**Impact:** Same as #4: KeyError wedges reuse and forces re-render or crash depending on call path.
**Fix applied:** Added `old.get("raw") and` before the exists() check.

### 6. `jobs.py:511` — `set_queue` 500s when a set's song file is missing (MEDIUM)
**Problem:** The queue check calls `spec.path(s["name"]).read_text(...)` for every song in the set spec with no existence check; `problems()` then never runs.
**Impact:** If any song listed in a set was deleted or never saved, "Queue this set" returns a raw `FileNotFoundError` 500 instead of a readable message naming the missing song.
**Fix applied:** Missing files now report `"the video file is not there: it was deleted or never saved"` in the standard bad-list, so the user sees which song is the problem.

### 7. `jobs.py:1091` — `_cut` IndexError on short stored split records (LOW)
**Problem:** `(prev[x] or [None, str(old[x])])[1]` assumes the previously stored split record is a 2-element list. If a stored record is a shorter list (e.g. `[3]`), `[1]` raises `IndexError`.
**Impact:** Camera-crept shot splitting (`_cut`) crashes and the judge re-shoot loop errors out on corrupted/old split records.
**Fix applied:** `prev[x][1] if isinstance(prev[x], list) and len(prev[x]) > 1 else str(old[x])`.

### 8. `engine/plan.py:228` — loop-marker insertion when prompt has no `" Audio:"` (LOW, defensive)
**Problem:** `i = st[-1]["prompt"].rfind(" Audio:")` returns `-1` if the marker is absent, and `prompt[:-1] + LOOPED + prompt[-1:]` chops the last character and re-inserts it at the end.
**Impact:** Low — `say()` always appends `" Audio:"`, so this only triggers on hand-edited prompts; but the corruption is silent (a mangled last character in the prompt).
**Fix applied:** Guard added: when the marker is absent, `LOOPED` is appended instead of splicing.

### 9. `app/index.js:879–894` — duplicate dead `if (d.mvsync)` block (LOW)
**Problem:** Two byte-identical `if (d.mvsync) {...}` blocks sit back to back in the action dispatcher. The second can never run (the first returns), so it is dead code from a copy-paste.
**Impact:** None at runtime — but it misleads readers and doubles the chance a future edit lands in only one copy.
**Fix applied:** Second block deleted (16 lines).

### 10. `app/index.js` — 7 double-encoded (mojibake) emoji (COSMETIC, real on disk)
**Problem:** Seven emoji were corrupted by a UTF-8 → cp1252 → UTF-8 double-encode somewhere in the file's history. Verified at byte level, e.g. line 495 held `\xc3\xb0\xc5\xb8\xe2\x80\x9d\xc2\x81` instead of `🔁`.
**Impact:** UI shows garbage like `ðŸ‘Ž` / `ðŸ"  File` instead of 👎 / 🔁 in the checks panel, judge notes, and delete buttons.
**Fixed lines (original numbering):** 494 (👍 and 👎), 495 (🔁), 496 (🖼), 526 (🖥), 547 (🗑), 961 (🗑). All repaired via cp1252 round-trip decode; CRLF line endings preserved.
**Note:** Line 206 has a literal `?` before "Making is paused" — the original emoji there is unrecoverable from the bytes; left as-is (it renders as a plain question mark, not garbage).

---

## Noted, NOT fixed (report-only — behavior preserved deliberately)

### A. `setup.py:178` — misleading disk-space wording
The check accepts `gb >= 11` but the message says "12 GB". Cosmetic; the threshold is what matters. Left unchanged.

### B. `director.py:205` — non-dict cast value raises TypeError
If a stored cast entry is not a dict (hand-edited yaml), `.get(...)` on it raises. Rare; would need a schema decision (skip vs. error) that goes beyond a minimal fix.

### C. `thumb.py:56` — `next()` without default
`next(...)` on an empty generator raises `StopIteration`. Callers currently guarantee non-empty input, but a defensive `next(..., None)` would be safer. Left unchanged to avoid altering behavior.

---

## Verified NOT bugs (checked during the audit)

- `jobs.py` `_judge` early-return at fails>=3 — documented/intended behavior.
- `pick()` validation, `_source()` precedence, `verdict()` signature — correct.
- `routes/api.py`, `plugin.json`, `tools/video_tools.py` (line 151 `import yaml` is present), `setup.py` resumable downloads, `describe.py` cache keying — no issues found.
- Shoot stretch cache key includes song name+size, maker key, still sha, prev's made, mute/lead — reuse logic is sound once #4/#5 are fixed; `turn=0` with stable seeds is by design.

---

## Needs manual testing

1. **Own-sync render** (#1): a video where you sync your own audio+video to a still, on a machine where ffmpeg is only in the plugin env.
2. **Restart-resume with fill** (#2): start a lyrics job with auto-fill, restart the daemon mid-job, confirm the fill still applies.
3. **Stray file in work dir** (#3): drop `shot1-backup.png` next to a video's stills, open the video page — should render, not 500.
4. **Set queue with a missing song** (#6): delete one song file listed in a set, hit Queue — should name the song instead of a raw error.
5. **UI emoji** (#10): open the checks/judge panel and the set page — icons should be 👍/👎/🔁/🖼/🖥/🗑.
6. **MV Sync button** (#9): click it once — GUI should open exactly one tab (previously the dead block was harmless, but confirm nothing referenced the second copy).

## Risks

- All fixes are minimal, local, and defensive; none change cache-key values for **well-formed** notes (the `before.get("made")` fix changes the key only when `"made"` was previously missing — in which case the old code crashed anyway, so no valid cache is invalidated).
- `index.js` could not be syntax-checked (no Node on this machine); the deletion was a contiguous 16-line block and the mojibake repair only touched non-ASCII runs, but a browser smoke-test of the page is advisable.
- Python files were compile-checked only; no runtime tests were run against a live Sapphire instance.