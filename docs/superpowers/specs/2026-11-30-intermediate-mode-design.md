# Intermediate mode: design

## Intent

Some arrangements come out too hard to play. The defaults are written that way on purpose: `arrange-vocal`'s right hand and `arrange-transcription`'s default are for listening, and even the playable mode's limits are an advanced player's (7 keys per hand, a twelfth's span, wide jumps). The user wants, on request, an arrangement a real intermediate pianist (about ABRSM grade 3 to 5) can play, faithful to the song: simpler technique, same musical identity.

## Goals, non-goals, anti-goals

- **Goal:** an `intermediate` mode, chosen on request, in all three arranging skills, gated by a deterministic check.
- **Non-goal:** changing the defaults, the `full` or `playable` modes, or the arranger agent.
- **Non-goal:** fingering. pianoize generates none, so nothing claims to verify it.
- **Anti-goal:** prose rules alone. Without the check, `clean` would still mean "fine for an advanced player". A separate `PIANOIZE_RULES.md` is out too: the arranger reads only the files its dispatch prompt names.

## Approaches

1. **Prose only** (a rules file plus a `CLAUDE.md` line, as first suggested): the arranger never reads it, and the check still passes advanced passages. Rejected.
2. **New hand files only:** the arranger is told the rules, but the check can't flag a span over an octave or four keys in a hand. Rejected.
3. **New hand files plus `check-arrangement --intermediate`** (picked): the rules tell the arranger how to write, the check makes "playable by an intermediate" measured and repeatable, as the project's rules ask.

## Design

### The check: `check-arrangement --intermediate`

Exclusive with `--full` (both given is a usage error). Without it nothing changes. It applies the playable rules with tighter limits, kept as separate constants in `src/pianoize/playability.py`:

| rule | playable (today) | intermediate |
| --- | --- | --- |
| keys held per hand (`notes`) | more than 7 flagged | more than 4 flagged |
| `span` listed | 17 to 19 semitones | 11 to 12 (a major seventh or an octave) |
| `span` flagged | more than 19 | more than 12 |
| `jump` | 19 st in < 0.2 s, 26 in < 0.36 s, > 36 always | 12 st in < 0.25 s, 17 in < 0.5 s, > 24 always |
| `repeat` (new) | not checked | one key struck again in one hand less than 0.15 s after its previous attack |

`crossing`, `melody`, `harmony` and a key struck twice at one tick are checked as in playable. `repeat` joins `RULES` and the report's order, and only the intermediate check produces it.

### The hands

- **`arranging/right-hand-intermediate.md`:** the melody on top, at most one or two notes under it, chord tones near it; no backing vocal or band lines on `R`, except a signature riff in the voice's gaps; no octave doubling of a running melody; fast ornaments and runs simplified to their main notes. The check runs with `--intermediate`, and the arrangement is clean when it flags nothing.
- **`arranging/left-hand-intermediate.md`:** simple figures that keep the hand in one position: compact broken chords, Alberti bass, bass plus a two-note chord, light stride or alternating bass where the song's groove asks; one figure per section; about four to six attacks a bar at most; bass and chords about C2 to C4, always below the right hand. Within the intermediate limits on `LH`.
- Both carry the user's rules in the project's style: fidelity first (melody, harmony, signature rhythms, structure); simplify the technique, not the identity; every note has a purpose; when in doubt, the simpler playable choice. They override "Take from the band" in `arranging-rules.md` where it would add parts.
- The report says each hand is written within the intermediate limits.

### The skills

- `arrange-cover` and `arrange-transcription`: an `intermediate` row in "Modes", chosen when the user asks for an intermediate or easier arrangement.
- `arrange-vocal`: a "Modes" table, its default the current pair, plus `intermediate`.
- `main-session.md` and `workflow.md` need no change: the hand files name the check's flag, as `right-hand-full.md` does with `--full`.

### Docs and tests

- `docs/arranging.md` "Checking": the flag, its limits and `repeat`.
- `docs/decisions.md` "Playable arrangements": the intermediate mode and its reason, edited in place.
- `CLAUDE.md` and the README's rules: the modes line names `intermediate`.
- Synthetic tests for each intermediate limit, `repeat`, and the `--full` exclusion.

## Left to the builder

The wording of the two hand files, within the rules above; where the intermediate constants sit in `playability.py`; the exact text of the skill descriptions' trigger phrases.
