# Piano fingering: design

Status: waiting for the user's approval. Part 1 of the hands project; part 2, the 3D hands, gets its own design.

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

Distances are measured in millimetres between key centres, not in semitones: E to F is wider than its one semitone suggests. For each pair of fingers there is a relaxed, a comfortable and a possible range, starting from the table in Parncutt et al. (1997), checked against the paper when it is entered. `--hand-size small|medium|large` scales them; medium is the default and plays an octave comfortably.

### Hard rules

A fingering that breaks one is never chosen:

- A finger plays one key at a time. The exception is the thumb or little finger across two neighbouring keys of one colour, struck together, at a high cost.
- A finger holding a note stays on it until the note ends.
- In a chord, and over held notes, the fingers run in the keys' order.
- No pair of fingers goes past its possible range.
- A user's fix is kept.

If an event has no fingering within these rules, the possible range is widened for that event alone and the place is reported as `strained`. If there are more keys than fingers can cover, the command stops with the place.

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
| `move` | shifting the hand's position, more for longer and faster moves |
| `chord` | uncommon shapes for a triad, a seventh chord or an octave |
| `repeat` | a repeated passage fingered unlike its first appearance |

A break before an event makes `cross`, `same` and `move` cheaper in proportion to the time the hand has free, so moves settle into rests. A repeated single key keeps its finger by default; changing fingers costs less when the repeat is faster than about 150 ms.

### The search

Dynamic programming finds the cheapest fingering of the whole hand part, not note by note. The state is the fingering of two consecutive events, so a cost can look at three in a row, which thumb crossings and position changes need. An event has a few dozen possible fingerings at most, so the search is exact. Costs are integers and ties go to the lower finger numbers, so the result never depends on float noise.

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

`fingering.json` has its own `format_version` and one line per note: `pitch`, `hand`, `on`, `finger`, in the arrangement's order. The arrangement JSON doesn't change. A fingering whose notes don't match the arrangement's is refused.

The number is drawn inside its note, near the bottom, and just above a note too short to hold it. Without `--fingering` every frame stays as it is now.

## Steps

Each ends with its tests passing and something to look at.

1. **Test set:** major and harmonic minor scales in all keys, over two octaves, both hands, up and down; arpeggios; triads and seventh chords with their inversions. Each has its accepted textbook fingerings, more than one where teachers differ.
2. **Single lines:** geometry, mirroring, ranges, crossings, black keys, the search and `--explain`.
3. **Chords and held notes.**
4. **Leaps, rests and repeated passages.**
5. **Numbers on the falling notes,** in the preview, the MP4 and the picker. The user reviews a whole song.
6. **Fixes.** Then a second song, to see that the rules generalise.

The hand's position over time, step 7 of the project, comes from this fingering and belongs to part 2.

## How we know it's good

- **Textbook:** every scale and arpeggio in the test set gets an accepted fingering.
- **Hard rules:** checked by a separate test over generated passages, not by the search's own code.
- **Exactness:** on short passages the search matches trying every fingering.
- **The user:** plays or reads through two songs. The target is that they would change fewer than 1 note in 20.
- **PianoPlayer:** places where the two differ are looked at by hand, as leads and not as errors.

## Constraints

- A new Python module and command; no new dependency, Python or npm.
- Song content stays in `work/`: the test set uses only scales, arpeggios, chords and made-up passages.
- Work stays on `feat/hands`. Before a pull request, the decisions go into `docs/decisions.md`, the formats into `docs/rendering.md`, and this file is removed. zeikar decides whether it goes in.

## Left to the builder

The weights' values, the module's layout, the exact look of the numbers, and the wording of messages.

## Calls made here, not by the user

The 60 ms legato limit, the 8-event repeat, the 1-in-20 target, medium as the default hand, the fixes file, and refusing full arrangements.
