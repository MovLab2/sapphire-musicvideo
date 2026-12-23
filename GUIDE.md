# Making a music video

One text file per video goes in: the song, the look of the people in it, and a list of shots. Out comes a finished
video with the lips on the words, a thumbnail and a report. You are the director: the plugin makes first choices, you
look and correct.

## The file

```yaml
title: Say the Word

song:
  style: Glossy R&B pop, 96 BPM, airy female lead vocal, finger snaps, soft 808 bass
  lyrics: |
    [Intro]

    [Verse]
    Ten p.m., hair's done, nowhere to be
    Satin and perfume and nobody to see

    [Chorus]
    Say the word and I'm awake
    Say it soft, that's all it takes

film: Glossy pop music video look, soft flattering light, pastel colours

cast:
  her:
    ref: sapphire
    who: a grown woman in her late twenties, sapphire-blue eyes
    look: long wavy brown hair in a lavender bow, a short lavender satin slip dress

places:
  home: a pastel penthouse at pink sunset, floor-to-ceiling windows, a city skyline

shots:
  - name: city
    at: Intro
    frame: "A penthouse at the top of a glass tower at pink sunset, seen from outside. No people."
    action: Clouds drift past and the city lights come on.
  - name: vanity
    at: Verse
    shot: medium
    frame: "A medium shot: {her} sits at a dressing table facing the camera, seen from the waist up, in {home}."
    action: She sings, sweet and unhurried, turning a perfume bottle in her hands.
  - name: perfume
    at: Satin and perfume
    cutaway: 4
    frame: "A close shot of a crystal perfume bottle on a white dressing table. No people."
    action: A mist of perfume drifts through the light.
  - name: chorus
    at: Chorus
    shot: close
    frame: "A close-up, from the chest up, in {home}: {her} faces the camera, one hand lifted with a ribbon in it."
    action: She sings, smiling, winding the ribbon around her fingers to the beat.
```

Only the lyrics are required. What is left out gets a default, listed on the page and in the tool's reply: a title,
a pop style, one singer in a black t-shirt and jeans, one shot for each section, a shot with no `at:` at the next
section no shot took, a waist-up frame of the first cast member. A shot that lands with no room after the one before
begins 5 s after it; an `at:` found nowhere is placed as if it had none; a shot past the song's end is left out. All of
it is said in where the shots landed. Defaults make a video, not a good one: write what matters.

### song

| field | meaning |
|---|---|
| `style` | What the music sounds like: genre, tempo, the voice, the instruments. Name ONE voice, the singer's (for her: "female lead vocal"). A second voice in the style, above all one of the other sex ("a male crew chorus"), can take over the whole song. |
| `lyrics` | The words. Section marks (`[Verse]`, `[Chorus]`, `[Bridge]` ...) go on lines of their own; a mark with no words under it is an instrumental section. Never write "(instrumental)" or other stage directions under a mark: every line is sung, so it may be sung. |
| `language` | Optional: the languages it is sung in, as two-letter codes. `en` (default), or `en, es` for a song that moves between English and Spanish. The song is then heard in each, so the shots are timed to the words in both. The song model was made for English and Chinese: other languages are a try, and a person has to listen. |
| `delivery` | Optional: `sings` (default), `raps`, `sings softly` ... the verb the video model is given. |
| `takes` | Optional, how many takes of the song to make and choose from (at most 8). Not written: 4 on a card of 24 GB or more, 2 on a smaller (slower) one. |
| `file` | Optional, `true`: use the song the person brought for this video on the page. Then none is made, and the lyrics only time the shots. The lyrics can be heard out of the song itself: `video_make` with `upto: lyrics` (or "Hear the words" on the page) writes them into a file whose lyrics are empty, with section marks guessed from what repeats and from pauses. A speech recogniser mishears sung words: read them and correct them, keeping the marks. |

The song model decides the length itself: about 11 seconds a sung line at a slow tempo, 3 to 6 at a quick one. A
short lyric can be a long song.

### cast, places, film

A cast member has a `look` (wardrobe and hair for this video), and may have a `ref` (the name of one of the pictures
kept on the page; the same face is then kept in every shot) and a `who` (age, build, eyes). Without a `ref` the person
is invented once and then kept. Two outfits of one person are two cast members with the same `ref`. `noun: man` for a man.

Cast is for people. An animal or a prop (a parrot on her shoulder, a sword) is written into the `frame` of the
shots it is in; a crowd in the background is too. A card is drawn for every cast member a shot names, as a person.

A place is a name for a sentence you would otherwise repeat. `film` is the look of the whole video, added to every still.
`drafts` (top level, 1 to 4) is how many pictures are drawn of each shot's still to pick from. Not written: 2 on a card
of 24 GB or more, 1 on a smaller (slower) one; a still that is not liked is drawn again with one click.
`captions` (top level) puts the lyrics on screen, timed to the singing: `on` (default: a subtitle track a player can
switch on, and a .srt beside the video), `burned` (always drawn into the picture, for a site that shows no subtitles), or `off`.

In a shot, `{her}` and `{home}` stand for the cast member and the place.

### shots

Shots are listed in the order they appear. Each runs until the next one begins.

| field | meaning |
|---|---|
| `at` | Where the shot begins: a section (`Chorus` means the next chorus not used yet, `Chorus 2` a particular one), the first words of a line (`"Ten p.m."`), or a time (`66` or `1:06`). Words that come back (a chorus line) are found after the shot before, so the same words three times land in order. Anchor to words, never to seconds, unless a moment has no words near it. |
| `frame` | One or two sentences: what the picture shows before anything moves. Say the framing in words that are true of the picture ("a medium shot ... seen from the waist up"): the camera moves to match whatever the words claim. |
| `action` | What happens during the shot. For a singing shot, how she sings it and what she does. |
| `shot` | `close`, `medium`, `full`, `wide`, or `scene` (nobody in it). It picks which of her pictures the still is drawn from (her face, or her whole figure); the `frame` words do the rest. It does not change how long anything runs. Default `medium` with a cast member in the frame, else `scene`. |
| `take` | How the shot is filmed. Not written: the whole shot is one take, played through until the next shot begins; only a shot longer than a minute is cut, once a minute. `one`: one take however long, never cut (a person drifts on a long one, so look at it). `2` to `8`: cut into that many takes, at gaps between the words where it can; each restart starts from another draft of the still, so it reads as a new angle. `loop`: one take that ends exactly on the still it began from, so it repeats seamlessly; best for places and quiet moments, as her lips close at the end. A video workflow of the person's own cannot carry a take on: it cuts at every clip of its own. |
| `cutaway` | Seconds (2 to 10). The shot is laid over the one running underneath, which carries on, so she is mid-song when the picture returns. |
| `name` | Names are what you pick, redo and look at a shot by. |
| `still` | The name of another shot, to start from its picture again (a reprise). |
| `hold` | Older files: seconds (3 to 60) one take may run before it starts again from the still. Use `take` instead. |
| `mute` | `true`: she is in the picture but does not sing (walking, listening). Set by itself when no words fall in the shot. |
| `singer` | Who sings when several people are in the frame, by position ("The woman in the middle"). |
| `refs` | Whether the still is drawn from the reference pictures. Not written: yes, except for a frame that says "from behind" (or "back to the camera"), where they would turn her to face the camera. `true` or `false` to decide it. |
| `reverse` | `true`: played backwards. |
| `camera` | Replaces "the camera is locked off" for a shot that should move. |

`thumbnail: {still: <shot>, text: <words>}` chooses the thumbnail's picture and words. Its point must be a face, not a
body, or video sites age-restrict it.

## Sets: several songs as one long video

A set (an evening in a lounge, a DJ set) is a list of videos played one after another and stitched into one long
video. Each song stays a video of its own, made, picked and redone on its own page. Its file:

```yaml
title: Late Lounge
join: crossfade            # how each song goes into the next, unless the song says otherwise
style: Late-night jazz lounge, brushed drums, upright bass, female lead vocal
film: Warm lounge light, red velvet, cinematic
cast:
  her: {ref: sapphire, who: a grown woman, look: a long sapphire sequin gown}
places:
  stage: a small round stage in a dim jazz lounge, a red curtain behind
songs:
  - opener
  - slow_burn: fade 3      # this one goes into the next with 3 s of silence
  - last_call
```

A video that says `set: late_lounge` takes the set's `style`, `film`, `cast` and `places` for whatever it leaves out
(its own always win), so one room, one dress and one face run through every song. "+ New song in this set" makes
such a video.

Joins: `crossfade` (the end of one song and the start of the next overlap by their fades, 2.5 s), `fade` (1.5 s of
black and silence between them), `fade 3` (that many seconds, at most 10), `cut` (straight on). Every song is brought
to the same loudness. Make set makes each song in turn, skipping one that is made and has not changed, then
stitches; changing only a join or the order only stitches again.

The made set has a Download button, a thumbnail and chapters. The thumbnail is a still of the first song with the
set's title in neon; `thumbnail: {song: slow_burn, still: <a shot of it>, text: Late Lounge Live}` chooses another,
and is drawn again as soon as the file is saved. The chapters (the second each song starts) are listed under the
player: click one to play from there, or Copy them into a YouTube description, where they become its chapters.

What keeps a long set alive is change: the tempo, the lead instrument and the energy of each song written into its
style; a song or two with no words (the band alone); a short spoken break between songs (a video of her talking,
`delivery: talks`, with her voice brought as the song); a second look for the second half (a second cast member with
the same `ref`); a different corner of the room for each kind of song.

## Writing a good one

- One thing happens per shot. An oddity (a floating island, a gull flying backwards) gets a shot of its own.
- Cut away to objects and places, not to her: a cutaway hides the take underneath, which is where a restart is free.
- Things that pull the camera in, to keep out of an `action`: "sings it to the camera", an "extreme close-up", an
  action on something outside the frame, a face tilted up, a walk towards the camera.
- What holds the camera back: her body has a job (she turns a shoe in her hand, swings her ankles, tilts a hat brim).
  A shot where she only stands or sits and sings goes from full body to her face in about six seconds, and to
  somebody else's face by ten. Keep those under seven seconds or give her hands something to do.
- Leaning on a window draws a smeared double of her in the glass.
- A sign, poster, screen or shirt with writing on it: give it its words in quotes (a neon sign reading "OPEN LATE").
  The stills model spells quoted words well; writing left unsaid comes out as made-up letters.
- "Both hands lifted" can draw two women. Name one hand, and say "one woman alone" where it matters.
- A person seen from behind: say "from behind" in the frame (then `refs` is off by itself), or the model turns them to face the camera.
- A close-up still shows only what the framing holds. Check what is left in the picture: a strapless dress in a
  chest-up shot reads as no dress.
- A look that names shoes or bare feet draws every still of that person head to toe, close-ups too. Leave feet out
  of the look; write them into the frame of a full shot that shows them.
- The stills model draws a person from the thighs up even when asked for "waist up", if their look names a skirt or
  trousers. For a true close shot write: "A head-and-shoulders portrait: only the face, hair and shoulders of {her}
  are in the picture".
- Seated stills come out facing the camera unless asked "sits sideways ... seen in profile from the side". Seated
  poses are also where the video model grows a third leg.
- "Dances" with a skirt in frame makes the skirt flare, and the camera may pull back to full body by itself.

## Lines that hold for every video

Everyone in it is plainly a grown adult, and clothed. Lyrics are suggestive at most. No real artist's name in any
prompt and no lookalike of a real person's face or voice. If someone else wrote the lyrics or a storyboard, they are
theirs: build it as written, and where it cannot be made as written, say so and say what you did instead.

## Directing

1. Write the file. It is checked when you save it: fix what it says. Every section of the song wants a shot of its
   own (or a cutaway): a shot runs until the next one begins, so a verse with no shot after it carries on under the
   chorus that follows.
2. Make the song first (`upto: song`). You are told where every shot landed and which run long; move them now, it
   costs nothing yet.
3. Make the stills and look at the sheet. For each still: is it the right person, is the framing what the words say,
   is anyone there who should not be, are the lips closed. Pick the other draft, or have one drawn anew.
4. Make the video. Look at the report, at the sheets, and at any shot that was flagged. In order of how often it
   happens:
   - The camera crept in and the face changed. Give the shot `take: 2` (or 3) so it starts again from its still, or
     split it into two shots, or cover the middle with a cutaway. Filming it again with the same words changes almost nothing.
   - Every shot plays through without starting over unless it says otherwise. One that should repeat: `take: loop`.
     The report counts the clips; far more clips than shots means something is cutting them (a `take:` number, an old `hold:`, or a video workflow of the person's own).
   - She sings where she should not, or does not where she should: `mute: true`, or move the shot's `at:`.
   - Something the model added (a hand, a second person). Keep it if it suits the song, else film the shot again.
5. Look at the thumbnail.

Editing the file and making the video again remakes only what the edit touched.

Nobody but a person can hear it. The song take is chosen by how many of the written words a speech recogniser hears;
whether the lips land on the words is a person's to judge, and so is which take sounds best. The checks and the
sheets do not see everything either (a sheet is one frame every three seconds). A person watches the whole video
before it is posted. Say so when you hand one over.
