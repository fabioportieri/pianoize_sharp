# Intermediate Mode Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** an `intermediate` arranging mode, chosen on request in all three arranging skills, gated by `check-arrangement --intermediate`.

**Architecture:** `playability.check` gains a second set of hand limits and a `repeat` rule, selected by an `intermediate` flag; the CLI exposes it, exclusive with `--full`. Two new hand files carry the writing rules and name the flag; each skill's "Modes" table gains an `intermediate` row (`arrange-vocal` gets a table). The arranger and the workflow are unchanged.

**Tech Stack:** Python 3, typer, mido, pytest, run with `uv run pytest`.

**Spec:** `docs/superpowers/specs/2026-11-30-intermediate-mode-design.md`

## Global Constraints

- Without `--intermediate` the check's output and exit code are unchanged, byte for byte.
- `--full` and `--intermediate` together are a usage error (exit 2).
- Intermediate limits: more than 4 keys held in a hand flagged; span over 10 semitones listed, over 12 flagged; jumps of 12 st or more in under 0.25 s, 17 or more in under 0.5 s, more than 24 at any speed; `repeat`: one key struck again in one hand less than 0.15 s after its previous attack in that hand.
- `crossing`, `melody`, `harmony` and a key struck twice at one tick are checked as in playable.
- Defaults, `full` and `playable` modes, `agents/arranger.md`, `workflow.md` and `main-session.md` don't change.
- Docs follow the project's rules: `decisions.md` entries edited in place; no song content anywhere; conventional commits on `main`, pushed; no `Co-Authored-By` line.

## Review Focus

- A key restruck with a passing-tone mark (`C3~`) still counts as a key for `repeat` (it does for `span`): pinned in Task 1.
- A restrike the build cuts (`separate_restrikes`) is timed from the restrike, not the written note: `repeat` reads attacks of the built notes, pinned in Task 1.
- A repeat across the two hands (C4 in `R`, then C4 in `L`) is not a `repeat`: one hand only, pinned in Task 1.
- A listed intermediate span alone still prints `clean` and exits 0: pinned in Task 2.
- A skill test that still expects `arrange-vocal` to have no "Modes" table must be updated, not left failing: Task 3.

---

### Task 1: Intermediate limits and the `repeat` rule in the check

**Files:**
- Modify: `src/pianoize/playability.py` (constants at lines 28-32, `RULES`, `_hand`, `check`, the module docstring)
- Test: `tests/test_playability.py`

**Interfaces:**
- Produces: `check(score, meter, tempo_map, full: bool = False, intermediate: bool = False) -> list[Finding]`; raises `ValueError` when both are true. `RULES == ("notes", "span", "jump", "repeat", "crossing", "melody", "harmony")`.

- [ ] **Step 1: Write the failing tests** in `tests/test_playability.py`. Add `intermediate=False` to the `checked` fixture's `run` and pass it to `check`. All at the fixture's default 120 bpm (a sixteenth 125 ms) unless noted:

```python
@pytest.mark.parametrize(
    ("right", "found"),
    [
        ("0:C4+D4+E4+F4+G4:4", [("notes", 0, "RH", True)]),  # 5 keys
        ("0:C4+D4+E4+F4:4", []),  # 4
    ],
)
def test_intermediate_flags_more_than_four_keys_in_a_hand(checked, right, found):
    assert summary(checked("bar 1 | N.C.", f"  R {right}", intermediate=True)) == found


@pytest.mark.parametrize(
    ("left", "found"),
    [
        ("0:C3+C#4:4", [("span", 0, "LH", True)]),  # 13
        ("0:C3+C4:4", [("span", 0, "LH", False)]),  # 12: listed
        ("0:C3+B3:4", [("span", 0, "LH", False)]),  # 11: listed
        ("0:C3+A#3:4", []),  # 10
    ],
)
def test_intermediate_flags_a_span_over_an_octave_and_lists_over_a_minor_seventh(
    checked, left, found
):
    assert summary(checked("bar 1 | N.C.", f"  L {left}", intermediate=True)) == found


@pytest.mark.parametrize(
    ("lines", "found"),
    [
        (("bar 1 | N.C.", "  L 0:C3:1 1:C4:1"), [("jump", 120, "LH", True)]),  # 12 in 125 ms
        (("bar 1 | N.C.", "  L 0:C3:1 1:B3:1"), []),  # 11 in 125 ms
        (("bar 1 | N.C.", "  L 0:C3:2 2:F4:2"), [("jump", 240, "LH", True)]),  # 17 in 250 ms
        (("bar 1 | N.C.", "  L 0:C3:2 2:E4:2"), []),  # 16 in 250 ms
        (
            ("bar 1 | N.C.", "  L 0:C2:4", "bar 2 | N.C.", "  L 0:C#4:4"),
            [("jump", 1920, "LH", True)],
        ),  # 25 in 2 s
        (("bar 1 | N.C.", "  L 0:C2:4", "bar 2 | N.C.", "  L 0:C4:4"), []),  # 24 in 2 s
    ],
)
def test_intermediate_jumps_are_tighter(checked, lines, found):
    assert summary(checked(*lines, intermediate=True)) == found


@pytest.mark.parametrize(
    ("lines", "found"),
    [
        (("  L 0:C3:1 1:C3:1",), [("repeat", 120, "LH", True)]),  # 125 ms
        (("  L 0:C3:1 1:C3~:1",), [("repeat", 120, "LH", True)]),  # a passing tone is still a key
        (("  L 0:C3:2 2:C3:2",), []),  # 250 ms
        (("  R 0:C4:1", "  L 1:C4:1"), []),  # two hands: no repeat
    ],
)
def test_intermediate_flags_a_key_restruck_in_one_hand_within_150_ms(checked, lines, found):
    assert summary(checked("bar 1 | N.C.", *lines, intermediate=True)) == found
```

Also: `test_a_repeat_names_its_key_and_gap` asserting the detail of `L 0:C3:1 1:C3:1` is `"C3 again in 125 ms"`; `test_the_playable_check_has_no_repeat_rule` asserting `checked("bar 1 | N.C.", "  L 0:C3:1 1:C3:1") == []`; `test_intermediate_and_full_together_raise` with `pytest.raises(ValueError)`; and `test_intermediate_still_checks_crossing_melody_and_harmony`, parametrized over the three line sets of `test_a_full_arrangement_still_checks_a_double_strike_the_melody_and_the_harmony` plus the first crossing case, asserting `summary(checked(*lines, intermediate=True)) == summary(checked(*lines))`.

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest tests/test_playability.py -q`
Expected: the new tests FAIL with `TypeError: ... unexpected keyword argument 'intermediate'`; the old ones pass.

- [ ] **Step 3: Implement in `src/pianoize/playability.py`**

Put the limits in a frozen dataclass `Limits(notes: int, span_max: int, span_wide: int, jumps: tuple[tuple[int, float], ...], jump_max: int, repeat: float | None)` with two instances: `PLAYABLE` from today's constants (`repeat=None`) and `INTERMEDIATE = Limits(4, 12, 10, ((12, 0.25), (17, 0.5)), 24, 0.15)`. Keep the old constant names as aliases of `PLAYABLE`'s fields only if something else imports them (grep first). `_hand` takes `limits: Limits` in place of the module constants. The `repeat` check sits in `_hand` after the jump: keep a `dict[int, float]` of each key's last attack time in this hand, and for each struck pitch whose previous attack is less than `limits.repeat` seconds earlier, append `Finding("repeat", tick, hand, f"{pitch_name(pitch)} again in {gap * 1000:.0f} ms", True)`. `check` raises `ValueError("--full and --intermediate exclude each other")` when both are set, and passes `INTERMEDIATE` or `PLAYABLE`. Insert `"repeat"` after `"jump"` in `RULES`. Update the module and `check` docstrings to name the intermediate limits.

- [ ] **Step 4: Run the tests**

Run: `uv run pytest tests/test_playability.py -q`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add src/pianoize/playability.py tests/test_playability.py
git commit -m "feat(check): intermediate hand limits and a repeat rule in the playability check"
```

### Task 2: `check-arrangement --intermediate` and its docs

**Files:**
- Modify: `src/pianoize/arrange_cli.py` (the `check-arrangement` command, ~line 156-185)
- Modify: `docs/arranging.md` ("Checking", line ~180-207)
- Test: `tests/test_playability.py`

**Interfaces:**
- Consumes: `playability.check(..., full=..., intermediate=...)` from Task 1.
- Produces: the CLI option `--intermediate`, named by Task 3's hand files.

- [ ] **Step 1: Write the failing tests**

```python
def test_cli_checks_an_intermediate_arrangement_with_intermediate(tmp_path, tick_midi, write_score):
    score = write_score("bar 1 | N.C.", "  R 0:C4+D4+E4+F4+G4:4")
    cover = _cover_file(tmp_path, tick_midi)
    assert _check_cli(score, cover).exit_code == 0
    result = _check_cli(score, cover, "--intermediate")
    assert result.exit_code == 1
    assert result.stdout == (
        "notes: 1 (1 flagged)\n  bar 1 pos 0  RH  notes  5 held: C4 D4 E4 F4 G4\nproblems: 1\n"
    )


def test_cli_lists_an_intermediate_span_and_stays_clean(tmp_path, tick_midi, write_score):
    result = _check_cli(
        write_score("bar 1 | N.C.", "  L 0:C3+C4:4"),
        _cover_file(tmp_path, tick_midi),
        "--intermediate",
    )
    assert result.exit_code == 0
    assert result.stdout == (
        "span: 1 (0 flagged)\n"
        "  bar 1 pos 0  LH  span  12 semitones, C3 to C4 (listed, not flagged)\n"
        "clean\n"
    )


def test_cli_refuses_full_with_intermediate(tmp_path, tick_midi, write_score):
    result = _check_cli(
        write_score("bar 1 | C", "  L 0:C3:4"),
        _cover_file(tmp_path, tick_midi),
        "--full",
        "--intermediate",
    )
    assert result.exit_code == 2
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest tests/test_playability.py -q -k cli`
Expected: the three new tests FAIL (no such option, exit 2 for the first two).

- [ ] **Step 3: Add the option** `intermediate: bool` (`--intermediate`), help text: "An intermediate arrangement: at most 4 keys a hand, a span up to an octave, shorter jumps and no key restruck within 150 ms in one hand. Excludes --full." Before loading, `raise typer.BadParameter("excludes --full", param_hint="--intermediate")` when both are set. Pass `intermediate=intermediate` to `playability.check`. Extend the docstring's first line: "Check a score is playable, by an intermediate with --intermediate, unless --full, …".

- [ ] **Step 4: Document it** in `docs/arranging.md` "Checking": add `[--full | --intermediate]` to the usage line; a paragraph after the `--full` one giving the intermediate limits from Global Constraints and that `repeat` is checked only there; a `repeat` row in the rule table after `jump`, detail example `C3 again in 125 ms`; note that the intermediate limits are for a grade 3 to 5 player ([decision](decisions.md#playable-arrangements)).

- [ ] **Step 5: Run the tests**

Run: `uv run pytest tests/test_playability.py tests/test_skills.py -q`
Expected: all PASS.

- [ ] **Step 6: Commit**

```bash
git add src/pianoize/arrange_cli.py tests/test_playability.py docs/arranging.md
git commit -m "feat(cli): check-arrangement --intermediate checks an intermediate pianist's limits"
```

### Task 3: The intermediate hand files and the skills' modes

**Files:**
- Create: `arranging/right-hand-intermediate.md`, `arranging/left-hand-intermediate.md`
- Modify: `skills/arrange-cover/SKILL.md`, `skills/arrange-transcription/SKILL.md`, `skills/arrange-vocal/SKILL.md`
- Modify: `docs/arranging.md` (the arranging skills section, ~lines 356-385), `docs/decisions.md` ("Playable arrangements"), `CLAUDE.md` (the "Arrangements are playable, or full by mode" rule), `README.md` (line 24)
- Test: `tests/test_skills.py` (`COMBINATIONS`)

**Interfaces:**
- Consumes: the `--intermediate` option from Task 2.
- Produces: mode `intermediate` in every arranging skill, its hands `right-hand-intermediate.md` and `left-hand-intermediate.md`; `arrange-vocal`'s current pair becomes its mode `standard`, the default.

- [ ] **Step 1: Write the failing test.** In `tests/test_skills.py`, add `"intermediate": ("right-hand-intermediate.md", "left-hand-intermediate.md")` as the last mode of each of the three skills, and replace `arrange-vocal`'s `{None: …}` with `{"standard": ("right-hand-full.md", "left-hand-accompaniment.md"), "intermediate": (…)}`.

- [ ] **Step 2: Run it to see it fail**

Run: `uv run pytest tests/test_skills.py -q`
Expected: `test_each_arranging_skill_names_its_combination` FAILS for all three skills.

- [ ] **Step 3: Write `arranging/right-hand-intermediate.md`**, in the style of `right-hand-playable.md` (title, one-line scope, then sections), saying:
  - for an intermediate pianist, about ABRSM grade 3 to 5; simplify the technique, not the song: melody, harmony, signature rhythms, motifs and structure stay;
  - the dump runs without `--every-note`; the check runs with `--intermediate`, and the arrangement is clean when it flags nothing;
  - the melody on top, one `M` note at a time; under it at most one or two chord tones on `R`, near it; no octave doubling of a running melody;
  - from the band, only a signature riff or fill in the voice's gaps; no backing-vocal line or band layers on `R`: this overrides "Take from the band" in `arranging-rules.md`;
  - fast ornaments, runs and repeated notes reduced to their main notes, held rather than restruck;
  - every note has a purpose; when in doubt, the simpler playable choice;
  - the limits it meets (from Global Constraints) and that fixes follow "Fixing the check" in `arranging-rules.md`, with `repeat` fixed by holding the note or striking it on the next beat;
  - the report says the right hand is written within the intermediate limits.

- [ ] **Step 4: Write `arranging/left-hand-intermediate.md`**, in the style of `left-hand-accompaniment.md`, saying:
  - simple figures in one hand position: compact broken chords, Alberti bass, a bass with a two-note chord, light stride or alternating bass only where the song's groove asks; with a cover, the cover's groove simplified to one of these;
  - one figure per section, named under "Left-hand figures" in `notes.md`; about four to six attacks a bar at most; no running wide arpeggios, no repeated fast octave leaps;
  - bass and chords about C2 to C4, always below the right hand; the chord's root, not every bass note; no tensions;
  - within the intermediate limits on `LH`, checked by the same `--intermediate` run the right-hand file names;
  - the report says the left hand is written within the intermediate limits.

- [ ] **Step 5: Add the modes to the skills.**
  - `arrange-cover` and `arrange-transcription`: a last row in "Modes", `` | `intermediate` | `<root>/arranging/right-hand-intermediate.md` | `<root>/arranging/left-hand-intermediate.md` | ``; in "Inputs", `<mode>` gains "or `intermediate`, when the user asks for an intermediate or easier arrangement: both hands within an intermediate pianist's limits"; the "Additional resources" line on the hands names the two new files; the frontmatter description adds the trigger "an intermediate (easier) arrangement".
  - `arrange-vocal`: replace "One front end and one file per hand, with no mode." with a "Modes" table, `standard`, the default (its current pair), and `intermediate`; the prompt's hand lines become `Right hand: <the mode's right hand above>` and `Left hand: <the mode's left hand above>`, preceded by "Dispatch the arranger with this prompt, its `Right hand:` and `Left hand:` lines from the mode's row:"; add the `<mode>` input and the same description trigger.

- [ ] **Step 6: Update the docs.**
  - `docs/arranging.md`: list the two hand files beside the others; add three rows to the combination table (each skill's `intermediate`, check `--intermediate`); in the following paragraph, `arrange-vocal` now has modes, and every skill writes `intermediate` when the user asks for it.
  - `docs/decisions.md` "Playable arrangements": a bullet stating the intermediate mode, its limits and its reason (the user found the defaults too hard to play and wants, on request, an arrangement an intermediate pianist can play, without changing the defaults).
  - `CLAUDE.md`: the modes rule gains one sentence: "On request, any arranging skill writes an intermediate arrangement, both hands within the intermediate limits (`check-arrangement --intermediate`)." README line 24 gains the same in its words.

- [ ] **Step 7: Run the whole suite**

Run: `uv run pytest -q`
Expected: all PASS.

- [ ] **Step 8: Commit and push**

```bash
git add arranging/right-hand-intermediate.md arranging/left-hand-intermediate.md skills tests/test_skills.py docs/arranging.md docs/decisions.md CLAUDE.md README.md
git commit -m "feat(arranging): an intermediate mode in every arranging skill, its hands within check-arrangement --intermediate"
git push origin main
```
