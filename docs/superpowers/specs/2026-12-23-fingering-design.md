# Piano fingering: design

Status: approved by the user on 2026-12-23, with the three changes from the readiness audit: the `habit` cost, the held-out test set, and the `fingers` key. Part 1 of the hands project; part 2, the 3D hands, gets its own design.

## Why

The user wants the falling-notes video to show two hands playing, as Concert Creator's videos did. What matters most to them is that the fingering is right from a pianist's point of view; the hands' graphics matter little. The arrangement names each note's hand but not its finger, so the fingering comes first. It is useful alone: finger numbers on the falling notes help someone learn the piece.

## Goals

- A finger, 1 (thumb) to 5, for every note of a playable or intermediate arrangement, that a pianist would find comfortable.
- Finger numbers on the falling notes, in the preview and the MP4.
- The user can fix a finger, and the notes around it are worked out again.
- A chosen finger can be explained, rule by rule.
- The same inputs give byte-identical output, with no LLM and no network.

## Not goals

- One "correct" answer. In the PIG study (arXiv 1904.10237) two pianists agreed on about 71% of notes, and the best model matched them on 64.5%.
- Full arrangements, which no hand has to be able to play. They are refused, with the places.
- Changing the arrangement to make it easier to finger, or moving a note to the other hand.
- Swapping fingers silently on a held key, pedalling, and the 3D hands.

**Anti-goal:** weights tuned until one song looks right. A correction changes a rule only if the rule is wrong in general.

## Approaches

1. **Our own rules, optimised over the passage. Chosen by the user.** Explainable, correctable and deterministic. The weights have to be set with care.
2. **PianoPlayer** (MIT). Quicker, but less control over held notes, corrections and explanations. Used by hand as a comparison, never as a dependency.
3. **A model learned from pianists' fingerings.** Closest to real habits, but the dataset's licence is unconfirmed and its choices are hard to explain or correct.

## How it works

### Input

The two-hand MIDI, read as `export-arrangement` reads it. Each hand is solved alone. A hand's notes become **events**, one per onset: the notes struck, and those still held.

A note that ends within 60 ms after the next onset counts as released: that is legato, not a held note.

### One hand, mirrored

The keyboard's pattern of black and white keys is symmetrical around D. The left hand is reflected around D4 (pitch `p` becomes `124 - p`) and solved as a right hand, so there is one set of rules and the two hands can't drift apart.

### Distances

Distances are measured between key centres, not in semitones: E to F is wider than its one semitone suggests. The comfort of a chord's shape is the exception: its fingers are the same in every key, though a fourth with a black key can be no wider than a third, so it is counted in semitones, as Parncutt's table is. For each pair of fingers there is a relaxed, a comfortable and a possible range, starting from Table 1 of [Parncutt et al. (1997)](https://static.uni-graz.at/fileadmin/_Persoenliche_Webseite/parncutt_richard/Pdfs/PaSlClRaDe97_FingeringModel.pdf), whose semitones are read as average distances on the keyboard. `--hand-size small|medium|large` scales them; medium is the default and plays an octave comfortably.

### Hard rules

A fingering that breaks one is never chosen:

- A finger plays one key at a time. The exception is the thumb or little finger across two neighbouring keys of one colour, struck together, at a high cost.
- A finger holding a note stays on it until the note ends.
- In a chord, and over held notes, the fingers run in the keys' order.
- No pair of fingers goes past its possible range.
- A user's fix is kept.

If an event has no fingering within these rules, a held key out of reach is let go early, as a pianist would with the pedal, and struck keys out of reach are stretched to; the fewest rules are broken, and each place is reported as `strained`. If there are more keys than fingers can cover, the command stops with the place.

### Costs

Lower is better. Each has a name, for the explanation:

| cost | what it discourages |
| --- | --- |
| `stretch` | a pair of fingers outside its relaxed, then its comfortable range |
| `cramp` | fingers squeezed closer than relaxed |
| `cross` | passing the thumb under, or a finger over it. Cheap for 3 and 4 with the thumb on a white key, dearer for 2, very dear for 5 |
| `tangle` | crossings without the thumb, such as 3 over 4 |
| `black` | the thumb or little finger on a black key; less in a chord that needs it, or when the whole hand is on black keys |
| `weak` | 4 and 5 in fast successions, and 3-4-5 in a row |
| `same` | one finger on two different keys in a row, unless a rest allows it |
| `leap` | taking the hand off the keys to land a fifth or more away, more the further it goes |
| `move` | after a rest, how far the hand goes |
| `chord` | uncommon shapes for a triad, a seventh chord or an octave |
| `habit` | in a scale or arpeggio of a known key, a finger other than its standard one. A preference, not a rule |
| `repeat` | a repeated passage fingered unlike its first appearance |

`habit` is there because comfort alone doesn't give the textbook scales: a prototype matched the thumbs of 11 of 24 major scales, 17 after a search over 1,243 random weightings, and 23 with a mild preference. Pianists put the thumb on the same keys in every octave, which no cost between neighbouring notes can see.

A break before an event makes what reaching it costs cheaper in proportion to the time the hand has free, so moves settle into rests; from half a second the hand is put down anew, and only `move` counts. A repeated single key keeps its finger by default; changing fingers costs less when the repeat is faster than about 150 ms.

### The search

Dynamic programming finds the cheapest fingering of the whole hand part, not note by note. The state is one event's fingering, which also gives the hand's position, so a cost sees the previous event and how far the hand moved. A longer memory is added only if a test shows it is needed. An event has a few dozen possible fingerings at most, so the search is exact. Costs are integers and ties go to the lower finger numbers, so the result never depends on float noise.

The first pass ignores repeats. Then passages of 8 or more events with the same pitches and rhythm are found, and a second pass adds the `repeat` cost against the first appearance.

### Fixes

A text file, using the places `check-arrangement` prints:

```
# bar  pos  hand  note  finger
12 4 RH F#5 3
```

A fix that names no note, names a note twice, or contradicts another is an error that names its line.

## What the user runs

```
pianoize finger ARRANGED.mid -o fingering.json [--fixes fixes.txt] [--hand-size medium] [--explain 12-14]
```

It prints the notes fingered per hand, each `strained` place, and with `--explain` each note's finger, its costs and the next best choice. `preview-video` and `render-video` take `--fingering fingering.json`, and the home page's picker accepts the file too.

`fingering.json` has its own `format_version` and a list named `fingers`, one line per note: `pitch`, `hand`, `on`, `finger`, in the arrangement's order. The list isn't named `notes`, because the picker takes a JSON with `notes` for an arrangement. The arrangement JSON doesn't change. A fingering whose notes don't match the arrangement's is refused.

The number is drawn inside its note, near the bottom, and just above a note too short to hold it. The thumbnail has no numbers. Without `--fingering` every frame stays as it is now.

## Steps

Each ends with its tests passing and something to look at.

| # | milestone | done when |
| --- | --- | --- |
| 1 | **Reference set:** scales, arpeggios and chords with their accepted fingerings, more than one where teachers differ, and a held-out set | every entry has a published source; the held-out set is never used for tuning |
| 2 | **Single lines** and `--explain` | the reference scales and arpeggios get an accepted fingering; a mirrored passage gets mirrored fingers; short passages match trying every option |
| 3 | **Chords and held notes** | an independent checker finds no broken hard rule over thousands of generated passages |
| 4 | **Leaps, rests and repeats** | repeated passages match, except where they join different music; two runs give identical bytes |
| 5 | **Numbers on the falling notes,** in the preview, the MP4 and the picker | without `--fingering` the frames are identical to before; the user reviews a whole song |
| 6 | **Fixes** | fixed fingers are always kept and bad lines are named; the user would change fewer than 1 note in 20 of a second song |

The hand's position over time, step 7 of the project, comes from this fingering and belongs to part 2.

## How we know it's good

- **Textbook:** every scale and arpeggio in the reference set gets an accepted fingering. With `habit` this is a weak test, since the answers are partly built in.
- **Held out:** scale fragments, broken chords and held notes with sourced fingerings, looked at only to judge, never to tune.
- **Hard rules:** checked by a separate test over generated passages, not by the search's own code.
- **Exactness:** on short passages the search matches trying every fingering.
- **The user:** plays or reads through two songs. The target is that they would change fewer than 1 note in 20.
- **PianoPlayer:** places where the two differ are looked at by hand, as leads and not as errors.

## Constraints

- `src/pianoize/fingering.py` (distances, rules, search, fixes and the JSON), `src/pianoize/finger_cli.py` (the command) and `viewer/js/fingers.js` (checking the file against the notes and drawing the numbers). No new dependency, Python or npm.
- The new tests run on Windows too, where part of the existing suite can't.
- Song content stays in `work/`: the test set uses only scales, arpeggios, chords and made-up passages.
- Work stays on `feat/hands`. Before a pull request, the decisions go into `docs/decisions.md`, the formats into `docs/rendering.md`, and this file is removed. zeikar decides whether it goes in.

## Left to the builder

The weights' values, the module's layout, the exact look of the numbers, and the wording of messages.

## Calls made here, not by the user

Letting a held key go before widening a reach, a chord's shape in semitones, the 60 ms legato limit, the 8-event repeat, the 1-in-20 target, medium as the default hand, the fixes file, and refusing full arrangements.
