# Music Video

A music video from one text file: the song, the look of the people in it, and a list of shots. The plugin writes the
song, times every shot to the words as they were actually sung, draws the first frame of each shot, films it with her
lips on the words, joins it all under the song, checks the result and makes a thumbnail. Everything is made on your
own computer through ComfyUI.

A person can do all of it on the page (Apps > Music Video), the AI can do all of it with her tools, and they can do
it together: both work on the same file.

## What it needs

- ComfyUI 0.35 or newer (it has YuE2's nodes built in), running, with the ComfyUI plugin turned on in Sapphire. ComfyUI
  makes everything: the song, the stills and the video. No custom nodes.
- An NVIDIA card of 16 GB or more. On 16 GB the video model does not fit on the card whole, so ComfyUI keeps part of
  it in the computer's memory: the computer then needs 32 GB of memory (64 GB is comfortable), and takes run about a
  tenth slower (measured on a 32 GB card held down to 15 GB free). The song model needs about 10 GB (its small int8 build less).
- Linux or Windows with conda (Miniconda), for a small environment of the plugin's own (ffmpeg and OpenCV, about
  1 GB). Windows has not been tried yet.
- About 65 GB of models. **Get everything** in Settings (the gear beside + New video) fetches them all into ComfyUI's models folder, one after another, and
  builds the plugin's small environment. A model you already have in ComfyUI's folders (under its own name or one of the
  other builds of it, in any subfolder) is found and used; nothing is ever written over, and every file is checked
  against the sha256 Hugging Face gives for it:
  - LTX-2.5 (the video), 40 GB, into ComfyUI's models folder. Its page asks for a Hugging Face account: agree to its
    licence there once and paste a token in Settings.
  - Qwen-Image-2.1 (the stills), 17 GB, into ComfyUI's models folder.
  - YuE2-3B (the song), 7.8 GB, or its int8 build at 4 GB (Settings > Models picks), from ComfyUI's own packing of it
    (Comfy-Org/YuE2), into ComfyUI's checkpoints folder.
  - A speech recogniser, 1.6 GB.
- ComfyUI on another computer works for everything, the song included: a computer with a small card can make its
  videos with a bigger one's ComfyUI. ComfyUI cannot be sent a model, so nothing is downloaded into it from here: the
  Set up tab lists each missing file with its link and the folder of ComfyUI's models it goes in (the song model:
  `models/checkpoints`). Save it there on that computer; ComfyUI finds it without a restart. This computer still gets
  the plugin's small environment and the speech recogniser (which runs on its card, or its processor).
- Sapphire 2.16.9 or newer.

A three-minute video is about an hour of rendering on an RTX 5090.

## Using it

**New video.** Give a title for an empty file, or say what the video is about and the AI writes the song and the
shots for you to edit.

**The tabs.** Video (the finished video, and a strip of its shots to jump between), Song, Look, Places and Shots are
the file as a form; Code is the same file as text. Save, Make and going to or from Code write the file first. The
format is in [GUIDE.md](GUIDE.md).

**Export and import.** Code and Video have Export: the file alone (.yaml), or to share (.zip: the file, the pictures
its cast uses and a song you brought). + New video imports either. Nothing here is written over: a picture of the
same name that is not the same picture comes in under a new name, and a title that is taken gets a number.

**Make stills** draws every picture and stops, for a look before the slow part. Click a draft to use it, or Draw
again. **Make video** does everything; only what changed since last time is made again, so fixing one shot costs one
shot.

**Each shot** is a row with its still and its time; it opens to show its still, its clip, what the checks flagged, and a note from the judge or from the AI.
Thumbs up, thumbs down with a few words, Film again, or change the row's words and Make video again.

**The song.** Four takes are made and the one whose words a speech recogniser heard best is used. Nobody but you can
hear them: play the takes and pick another if you like. Or bring a song of your own (Use my own song).

**I watched the whole video.** The checks measure joins, stray cuts and the camera creeping in, and the judge looks at
eight frames of a take. Neither sees everything. Watch it before you post it.

## The AI

With the plugin's tools in her toolset she can write a video, have it made, look at the stills and the takes, pick
drafts, redo shots and leave notes on rows. A job runs in the background and her chat is told when it ends. Ask her
in a chat, or give a scheduled task the idea ("make tonight's video about ..."). She can open the page beside the
chat for you.

Settings > Plugins > Music Video has **Your rules for every video**: she reads them with the guide, and so does the
judge.

Music videos are not made from a private chat: the files live outside it.

## Other models

Settings > Plugins > Music Video > Advanced, or the Models tab of the page's Settings:

- **Stills workflow**: one of your image workflows in the ComfyUI plugin. With two picture inputs it keeps her face
  as the built-in one does; with one, less well; with none she is drawn from words alone.
- **Video workflow**: one of your video workflows that starts from a picture. It is not given the song, so nobody's
  lips follow the words, and every take is as long as that workflow's clip: a video cut to the song, not sung.
- **Your own song**: tick it on the video's page and upload the file. Or start a video from it (+ New video > Start from a song you have): its words are heard by a speech recogniser (Base, Medium, Large v3 or Large v3 Turbo, each downloaded the first time) and written in as the lyrics, with the sections guessed, for you to correct.
- **One take, a loop, or cut**: every shot plays through as one take unless its Take says to loop (end on the picture it began with) or to cut it into 2 to 6 takes. Only a shot over a minute is cut by itself. The Shots tab shows each shot's clips, and warns when there are far more clips than shots.
- **Settings** (the gear beside + New video) has four tabs: Set up, Models, Judge, and Rules & guide.
- **A song you have, made into a video**: + New video > Start from a song you have. Pick who sings it (one of your pictures, or someone invented) and, if you like, a line about the look. Its words are heard, then the AI writes the film look, the outfit, the places and the shots around them, quiet parts still and close, loud parts wide. You look it over and press Make video. A video with lyrics and no shots has **Write the shots for me** on its Shots tab.
- **Lyrics on screen** (Song tab): subtitles you can switch on (in the page's player, most players, and as a .srt download), burned into the picture, or none. Changing it remakes only the finished file.
- **+ Take** on the Song tab sings one more take of the song to choose from.
- **The judge looks at the stills too**, before anything is filmed: it picks the best draft of each (never over one you picked) and has a still with no usable draft drawn again.
- **The judge** (Judge tab): pick a vision model, or nobody to switch it off (nothing is then sent to it at all). Pick how picky it is: Easy-going (only what ruins a take, 8 frames), Normal (one frame every 3 s) or Picky (fingers, teeth, eyes, writing; one frame every 2 s; small things become grey "minor" notes, never flags). Each level shows exactly what it is told. Add your own things to look for. It is told who is in the shot and whether they sing. **Judge again** on a made video's Shots tab has every take looked at anew.
- **The words behind it** (Rules & guide tab): the guide the AI directs from can be rewritten; yours is kept apart from the plugin and survives updates.

## Where things are kept

- `user/musicvideo/<video>/`: the file, your picks, the finished video, the thumbnail and the report.
- `user/musicvideo/_pictures/`: pictures of people a cast may name.
- `user/models/musicvideo/work/<video>/`: every take, still, clip and sheet, about a gigabyte a video. Backups skip
  it; all of it can be made again from the file.

## Licences

The plugin's code is MIT. It ships no model. What the models allow is theirs to say; read them before you earn money
with a video.

- YuE2-3B (the song): CC BY-NC 4.0 on the weights, with an added permission (2026-09-16) for individual creators to
  publish, sell and monetize what they make with it. Companies need a licence.
- LTX-2.5 (the video): free for use below ten million dollars of yearly revenue.
- Qwen-Image-2.1 (the stills): a research licence. Its makers have said the pictures are the user's, but the licence
  itself does not allow commercial use of the model, and the two have not been squared.
