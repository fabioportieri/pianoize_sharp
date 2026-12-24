import json
import re
from itertools import combinations, pairwise, product
from random import Random

import mido
import pytest
from fingerings import CHORDS, REFERENCE
from typer.testing import CliRunner

from pianoize import fingering, roll
from pianoize.cli import app
from pianoize.fingering import FINGERS, MIRROR, Event
from pianoize.notes import Note
from pianoize.video import VIEWER

C_SCALE = [60, 62, 64, 65, 67, 69, 71, 72]


WIDENED_LATER = {("Hanon 7", "RH"), ("Hanon 7", "LH"), ("Hanon 8", "LH"), ("Hanon 9", "LH")}


def solve(pitches, hand):
    """The choices of a line of single notes."""
    solved = fingering.solve([Event((pitch,)) for pitch in pitches], hand)
    assert not solved.strained
    return [choices[pitch] for choices, pitch in zip(solved.choices, pitches, strict=True)]


def fingers(pitches, hand="RH"):
    return [choice.finger for choice in solve(pitches, hand)]


def total(choices):
    return sum(sum(choice.costs.values()) for choice in choices)


def cost_of(pitches, played):
    """A line's cost by the costs themselves, not the search, for a right hand without a run."""
    costs = sum(
        sum(fingering._play(f, p, None).values()) for f, p in zip(played, pitches, strict=True)
    )
    pairs = list(zip(played, pitches, strict=True))
    moves = [
        {} if key == to else fingering._arrive(((key, was),), finger, to, 1, 0, 1.0)
        for (was, key), (finger, to) in pairwise(pairs)
    ]
    again = [
        fingering.WEIGHTS["swap"] * (was != finger)
        for (was, key), (finger, to) in pairwise(pairs)
        if key == to
    ]
    return costs + sum(again) + sum(sum(move.values()) for move in moves)


@pytest.mark.parametrize("passage", REFERENCE, ids=lambda p: f"{p.name} {p.hand}")
def test_a_reference_passage_gets_a_published_fingering(passage):
    if (passage.name, passage.hand) in WIDENED_LATER:
        pytest.xfail("the hand widens once a bar either way, at another note than the book's")
    assert passage.takes(fingers(passage.pitches, passage.hand))


def test_five_neighbouring_keys_take_the_five_fingers():
    assert fingers([60, 62, 64, 65, 67]) == [1, 2, 3, 4, 5]
    assert fingers([48, 50, 52, 53, 55], "LH") == [5, 4, 3, 2, 1]


def test_an_octave_of_a_scale_passes_the_thumb():
    assert fingers(C_SCALE) == [1, 2, 3, 1, 2, 3, 4, 5]


@pytest.mark.parametrize(
    "line",
    [
        [60, 64, 62, 65, 64, 67],
        [61, 63, 66, 68, 70, 68, 66],
        [72, 71, 69, 67, 65, 67, 62, 60, 59],
        [60, 60, 67, 72, 64],
    ],
)
def test_a_mirrored_line_gets_the_mirrored_fingers(line):
    # None is a scale of an octave: C major reflects onto its own keys, but its home, C, onto E.
    assert fingers(line) == fingers([MIRROR - pitch for pitch in line], "LH")


@pytest.mark.parametrize(
    "line",
    [
        [60, 64, 62, 65, 64, 67],
        [61, 60, 63, 68, 66, 73],
        [72, 60, 72, 71, 71, 58],
        [66, 70, 73, 78, 75, 74],
    ],
)
def test_no_other_fingering_of_a_short_line_is_cheaper(line):
    choices = solve(line, "RH")
    every = {played: cost_of(line, played) for played in product(FINGERS, repeat=len(line))}
    cheapest = min(every.values())
    assert total(choices) == cheapest
    # Of equals, the first with the lower finger.
    assert tuple(c.finger for c in choices) == min(p for p, c in every.items() if c == cheapest)
    for at, choice in enumerate(choices):
        refitted = {
            finger: min(cost for played, cost in every.items() if played[at] == finger)
            for finger in FINGERS
            if finger != choice.finger
        }
        assert refitted[choice.other] == min(refitted.values()) == cheapest + choice.margin


def test_the_same_fingers_an_octave_away():
    line = [60, 64, 62, 65, 64, 67, 70, 74]
    assert fingers(line) == fingers([pitch + 12 for pitch in line])


def test_a_key_struck_again_keeps_its_finger():
    played = fingers([60, 64, 64, 64, 67])
    assert played[1] == played[2] == played[3]


def test_a_note_alone_and_no_note():
    assert solve([], "RH") == []
    (alone,) = solve([60], "RH")
    assert alone.pitch == 60
    assert alone.costs == {}
    assert alone.margin == 0


def test_a_long_line_of_one_octave_apart_leaps_has_a_fingering():
    assert len(solve([60, 72] * 200, "RH")) == 400


def line_of(pitches, length=240, step=240):
    return [(at * step, at * step + length, pitch, 80) for at, pitch in enumerate(pitches)]


@pytest.fixture
def run(tmp_path, hands_midi):
    """`pianoize finger` on a MIDI of the two hands given, and where it writes."""

    def finger(right, left, *options):
        midi = tmp_path / "arranged.mid"
        hands_midi(right, left).save(midi)
        out = tmp_path / "fingering.json"
        arguments = ["finger", str(midi), "-o", str(out), *options]
        return CliRunner().invoke(app, arguments), midi, out

    return finger


def test_the_file_has_the_arrangements_notes_in_its_order(run):
    result, midi, out = run(line_of(C_SCALE), line_of([48, 50, 52, 53, 55]))
    assert result.exit_code == 0, result.output
    assert result.stdout == "fingers: 8 right hand, 5 left hand\n"
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["format_version"] == fingering.FORMAT_VERSION
    assert "notes" not in data
    exported = roll.export(mido.MidiFile(midi))["notes"]
    keys = ("pitch", "hand", "on")
    assert [[f[k] for k in keys] for f in data["fingers"]] == [
        [n[k] for k in keys] for n in exported
    ]
    right = [f["finger"] for f in data["fingers"] if f["hand"] == "right"]
    left = [f["finger"] for f in data["fingers"] if f["hand"] == "left"]
    assert right == [1, 2, 3, 1, 2, 3, 4, 5]
    assert left == [5, 4, 3, 2, 1]


def test_two_runs_write_the_same_bytes(run):
    hands = line_of([61, 65, 68, 73, 70, 66]), line_of([48, 55, 52, 55])
    first = run(*hands)[2].read_bytes()
    assert run(*hands)[2].read_bytes() == first


def test_explain_prints_only_the_bars_asked_for(run):
    # Eighths in 4/4: the ninth note starts bar 2.
    result, _, _ = run(line_of([*C_SCALE, 74, 76]), [], "--explain", "2-2")
    lines = result.stdout.splitlines()
    assert len(lines) == 3
    assert lines[0].startswith("bar 2 pos 0  RH  D5  ")
    assert "  next " in lines[0]


def test_explain_takes_a_range_of_bars(run):
    result, _, out = run(line_of([60]), [], "--explain", "2")
    assert result.exit_code == 2
    assert "--explain" in result.output
    assert not out.exists()


def chord(*pitches, hand="RH", size="medium"):
    """The fingers of a chord on its own, from its lowest key."""
    (choices,) = fingering.solve([Event(pitches)], hand, size).choices
    return [choices[pitch].finger for pitch in pitches]


@pytest.mark.parametrize("solid", CHORDS, ids=lambda c: f"{c.name} {c.hand}")
def test_a_chord_gets_a_published_fingering(solid):
    if (solid.name, solid.hand) == ("C major octave chord", "LH"):
        pytest.xfail("5-3-2-1 for the one source's 5-4-2-1: a known miss, not tuned for")
    assert solid.takes(chord(*solid.pitches, hand=solid.hand))


def test_an_octave_takes_the_outer_fingers():
    assert chord(60, 72) == [1, 5]
    assert chord(36, 48, hand="LH") == [5, 1]


def test_six_keys_put_the_thumb_or_little_finger_across_two_neighbours():
    # C and D, a white key apart, are the only two one finger covers.
    assert chord(60, 62, 65, 68, 70, 73) == [1, 1, 2, 3, 4, 5]


@pytest.mark.parametrize("line", [(62, 69, 72), (62, 72, 71), (71, 69, 67, 65)])
def test_a_line_leaves_a_chord_by_another_finger(line):
    events = [Event((60, 72)), *(Event((pitch,)) for pitch in line)]
    solved = fingering.solve(events, "RH")
    chord = {choice.finger for choice in solved.choices[0].values()}
    assert solved.choices[1][line[0]].finger not in chord


def test_a_chord_shape_moves_along_the_keys_as_it_is():
    chords = [Event((60, 64, 67)), Event((62, 65, 69)), Event((64, 67, 71))]
    solved = fingering.solve(chords, "RH")
    assert [[c.finger for c in at.values()] for at in solved.choices] == [[1, 3, 5]] * 3


def test_a_held_key_keeps_its_finger_under_the_line_above_it():
    held = Event((60,))
    line = [Event((pitch,), held=(60,)) for pitch in (67, 69, 71, 69, 67)]
    solved = fingering.solve([held, *line], "RH")
    assert not solved.strained
    assert solved.choices[0][60].finger == 1
    assert all(1 not in [c.finger for c in choices.values()] for choices in solved.choices[1:])


def test_a_held_key_out_of_reach_is_let_go_and_reported():
    solved = fingering.solve([Event((36,)), Event((60,), held=(36,))], "LH")
    assert solved.strained == {1: ["lets go of C2 early"]}


def test_a_chord_out_of_reach_is_stretched_and_reported():
    solved = fingering.solve([Event((60, 79))], "RH")
    assert [solved.choices[0][key].finger for key in (60, 79)] == [1, 5]
    assert solved.strained == {0: ["stretches from C4 to G5 with 1 and 5"]}


def test_a_tenth_is_within_a_large_hand_only():
    tenth = [Event((60, 76))]
    assert fingering.solve(tenth, "RH", "medium").strained
    assert not fingering.solve(tenth, "RH", "large").strained
    ninth = [Event((60, 74))]
    assert not fingering.solve(ninth, "RH", "medium").strained
    assert fingering.solve(ninth, "RH", "small").strained


def played(events, hand="RH"):
    """Each event's fingers, from its lowest key."""
    solved = fingering.solve(events, hand)
    assert not solved.strained
    return [[c.finger for c in choices.values()] for choices in solved.choices]


def test_a_line_runs_down_to_the_thumb_and_the_hand_jumps_to_the_next_chord():
    line = [Event((pitch,)) for pitch in (72, 70, 68, 67)]
    fingers = played([Event((67, 74)), *line, Event((61, 70))])
    assert fingers == [[1, 5], [4], [3], [2], [1], [1, 5]]


@pytest.mark.parametrize(
    ("after", "finger"), [((83, 81, 79, 77), 5), ((86, 88, 89, 91), 1)], ids=["down", "up"]
)
def test_a_leap_lands_on_the_finger_the_line_goes_on_from(after, finger):
    assert played([Event((pitch,)) for pitch in (60, 84, *after)])[1] == [finger]


def test_the_hand_moves_in_a_rest_without_passing_the_thumb():
    first, second = (60, 62, 64, 65, 67), (69, 71, 72, 74, 76)
    joined = [Event((pitch,)) for pitch in first + second]
    assert sum(played(joined), []) != [1, 2, 3, 4, 5] * 2
    apart = joined[:5] + [Event((69,), rest=1000)] + joined[6:]
    assert sum(played(apart), []) == [1, 2, 3, 4, 5] * 2


def test_a_key_struck_again_fast_changes_fingers():
    slow = sum(played([Event((67,), since=300)] * 4), [])
    assert len(set(slow)) == 1
    fast = sum(played([Event((67,), since=100)] * 4), [])
    assert all(a != b for a, b in pairwise(fast))


PHRASE = (67, 64, 65, 69, 67, 72, 71, 67, 64, 62, 65, 64)


def test_a_repeated_passage_is_fingered_as_the_first_time():
    # Reached from below and left upwards, then reached from above and left downwards.
    line = (60, 62, *PHRASE, 72, 76, 79, 84, 81, *PHRASE, 59, 57, 55)
    fingers = sum(played([Event((pitch,), step=240) for pitch in line]), [])
    first, again = fingers[2:14], fingers[19:31]
    assert first[2:-2] == again[2:-2]


def test_the_same_keys_in_another_rhythm_are_no_repeat():
    steady = [Event((pitch,), step=240) for pitch in PHRASE]
    swung = [Event((pitch,), step=320 if at % 2 else 160) for at, pitch in enumerate(PHRASE)]
    assert fingering.repeats(steady + steady) == {at + 12: at for at in range(12)}
    assert fingering.repeats(steady + swung) == {}


def test_seven_events_are_too_few_to_repeat():
    seven = [Event((pitch,), step=240) for pitch in PHRASE[:7]]
    between = [Event((50,), step=240)], [Event((52,), step=240)]
    assert fingering.repeats(seven + between[0] + seven + between[1]) == {}


def test_the_times_of_an_event_come_from_the_notes():
    def note(on, off, pitch):
        return Note(on, off, pitch, 80, on / 1000, off / 1000)

    timed = fingering.events([note(0, 200, 60), note(0, 900, 48), note(500, 700, 62)])
    assert timed == [
        (0, Event((48, 60))),
        (500, Event((62,), held=(48,), rest=300, since=500, step=500)),
    ]


# Parncutt's practical limits, written out again: the least in semitones, the most in average ones.
REACH = {
    (1, 2): (1, 10), (1, 3): (1, 12), (1, 4): (1, 14), (1, 5): (1, 15), (2, 3): (1, 5),
    (2, 4): (1, 7), (2, 5): (2, 10), (3, 4): (1, 4), (3, 5): (1, 7), (4, 5): (1, 5),
}  # fmt: skip
WHITES_BELOW = (0, 0.5, 1, 1.5, 2, 3, 3.5, 4, 4.5, 5, 5.5, 6)


def along(key):
    return 12 * (key // 12) + 12 / 7 * WHITES_BELOW[key % 12]


def broken_rules(events, played, hand):
    """Every hard rule a fingering breaks, worked out from the notes and fingers alone. `played`
    is each event's struck keys with their fingers."""
    broken = []
    down = {}  # key -> finger, of the keys sounding
    for at, (event, struck) in enumerate(zip(events, played, strict=True)):
        if set(struck) != set(event.struck):
            broken.append((at, "a note without a finger"))
        down = {key: down[key] for key in event.held} | struck
        for low, high in combinations(sorted(down), 2):
            first, second = down[low], down[high]
            if hand == "LH":
                first, second = second, first
            if first == second:
                together = low in struck and high in struck and first in (1, 5)
                black = [key % 12 in (1, 3, 6, 8, 10) for key in (low, high)]
                if not (together and black[0] == black[1] and high - low <= 2):
                    broken.append((at, "one finger on two keys"))
            elif first > second:
                broken.append((at, "fingers out of order"))
            elif low in struck or high in struck:
                least, most = REACH[first, second]
                if high - low < least or along(high) - along(low) > most + 1e-9:
                    broken.append((at, "out of reach"))
    return broken


def passage(random):
    """A made-up hand part: chords and single keys near a centre that wanders, some keys held."""
    centre, sounding, events = random.randint(45, 80), {}, []
    wide = random.choice((3, 5, 7))
    for at in range(random.randint(3, 14)):
        centre = min(max(centre + random.randint(-3, 3), 40), 90)
        held = [key for key, until in sounding.items() if until > at]
        room = [key for key in range(centre - wide, centre + wide + 1) if key not in held]
        most = max(1, min(4, 5 - len(held)))
        if len(held) == 5:
            held.pop()
        struck = random.sample(room, min(random.randint(1, most), random.randint(1, most)))
        sounding = {key: sounding[key] for key in held}
        sounding |= {key: at + random.choice((1, 1, 1, 1, 1, 2, 4)) for key in struck}
        events.append(Event(tuple(sorted(struck)), tuple(sorted(held))))
    return events


@pytest.mark.parametrize("hand", ["RH", "LH"])
def test_no_hard_rule_is_broken_over_generated_passages(hand):
    random = Random(f"fingering {hand}")
    clean = 0
    for _ in range(1000):
        events = passage(random)
        solved = fingering.solve(events, hand)
        played = [{key: c.finger for key, c in choices.items()} for choices in solved.choices]
        broken = broken_rules(events, played, hand)
        # A rule is broken only where the solver says so, or later, over a key it let go.
        if not solved.strained:
            assert broken == [], events
            clean += 1
        elif broken:
            assert min(at for at, _ in broken) >= min(solved.strained), events
    assert clean > 500


def every_way(events, hand):
    """All the ways to finger a few events that break no hard rule."""
    keys = [(at, key) for at, event in enumerate(events) for key in event.struck]
    for fingers in product(FINGERS, repeat=len(keys)):
        played = [{} for _ in events]
        for (at, key), finger in zip(keys, fingers, strict=True):
            played[at][key] = finger
        if not broken_rules(events, played, hand):
            yield played


def test_a_passage_is_strained_only_where_no_fingering_keeps_the_rules():
    random = Random("strained")
    seen = {True: 0, False: 0}
    for _ in range(400):
        events = passage(random)[:3]
        if sum(len(event.struck) for event in events) > 6:
            continue
        possible = any(True for _ in every_way(events, "RH"))
        assert possible == (not fingering.solve(events, "RH").strained), events
        seen[possible] += 1
    assert min(seen.values()) > 10


def test_no_other_fingering_of_short_chords_is_cheaper():
    random = Random("cheapest")
    compared = 0
    for _ in range(150):
        events = passage(random)[:3]
        if sum(len(event.struck) for event in events) > 5:
            continue
        costs = [fingering.cost(events, played, "RH") for played in every_way(events, "RH")]
        if costs:
            solved = fingering.solve(events, "RH")
            assert sum(total(c.values()) for c in solved.choices) == min(costs), events
            compared += 1
    assert compared > 30


def test_mirrored_chords_get_the_mirrored_fingers():
    random = Random("mirror")
    for _ in range(100):
        events = passage(random)
        mirrored = [
            Event(
                tuple(sorted(MIRROR - key for key in event.struck)),
                tuple(sorted(MIRROR - key for key in event.held)),
            )
            for event in events
        ]
        right = fingering.solve(events, "RH").choices
        left = fingering.solve(mirrored, "LH").choices
        assert [{MIRROR - k: c.finger for k, c in at.items()} for at in left] == [
            {k: c.finger for k, c in at.items()} for at in right
        ]


def test_the_command_fingers_chords_and_held_notes(run):
    right = [(0, 480, 60, 80), (0, 480, 64, 80), (0, 480, 67, 80)]
    left = [(0, 960, 48, 80), (480, 960, 52, 80)]
    result, _, out = run(right, left)
    assert result.exit_code == 0, result.output
    data = json.loads(out.read_text(encoding="utf-8"))
    by_pitch = {f["pitch"]: f["finger"] for f in data["fingers"]}
    assert [by_pitch[pitch] for pitch in (60, 64, 67)] == [1, 3, 5]
    assert by_pitch[48] > by_pitch[52]


def test_a_note_held_under_the_next_counts_as_held_past_legato(run):
    # At 120 bpm a tick is 1/960 s: 57 ticks are 59 ms and 58 are 60.4. C2 and C4 are out of one
    # hand's reach.
    assert "strained" not in run([], line_of([36, 60], length=240 + 57))[0].stdout
    result = run([], line_of([36, 60], length=240 + 58))[0]
    assert result.exit_code == 0
    assert "strained: bar 1 pos 2  LH  lets go of C2 early\n" in result.stdout


def test_hand_size_is_an_option(run):
    tenth = [(0, 480, 60, 80), (0, 480, 76, 80)]
    assert "strained: bar 1 pos 0  RH  stretches" in run(tenth, [])[0].stdout
    assert "strained" not in run(tenth, [], "--hand-size", "large")[0].stdout


def test_more_keys_than_fingers_cover_are_refused_with_the_place(run):
    keys = [(1920, 2400, pitch, 80) for pitch in (60, 63, 65, 68, 70, 73)]
    result, _, out = run(keys, [])
    assert result.exit_code == 1
    assert "bar 2 pos 0: the right hand holds 6 keys" in result.output
    assert not out.exists()


def test_the_viewer_reads_this_format_version():
    script = (VIEWER / "js" / "fingers.js").read_text(encoding="utf-8")
    declared = re.search(r"^export const FORMAT_VERSION = (\d+);", script, re.M)
    assert int(declared[1]) == fingering.FORMAT_VERSION


def test_a_fix_is_kept_and_the_notes_around_it_follow():
    line = [Event((pitch,)) for pitch in (60, 62, 64, 62, 60)]
    free = [[c.finger for c in at.values()] for at in fingering.solve(line, "RH").choices]
    fixed = fingering.solve(line, "RH", fixes={2: {64: 5}})
    fingers = [[c.finger for c in at.values()] for at in fixed.choices]
    assert free[2] != [5]
    assert fingers[2] == [5]
    assert fingers[1] != free[1]
    assert fixed.choices[2][64].other is None


def test_a_fix_of_a_passages_first_time_holds_for_its_repeats():
    line = [Event((pitch,), step=240) for pitch in PHRASE * 2]
    solved = fingering.solve(line, "RH", fixes={5: {72: 4}})
    assert [solved.choices[at][72].finger for at in (5, 17)] == [4, 4]


@pytest.mark.parametrize("at", range(18, 23))
@pytest.mark.parametrize("finger", FINGERS)
def test_the_notes_around_a_fix_in_a_repeat_follow_it_and_not_the_first_time(at, finger):
    phrase = [Event((pitch,), step=240) for pitch in (59, 57, *PHRASE)]
    # The same notes in another rhythm the first time: no repeat, so nothing to follow.
    other = [Event((pitch,), step=240 + 60 * (n % 2)) for n, pitch in enumerate(PHRASE)]
    fixes = {at: {phrase[at - 12].struck[0]: finger}}

    def near(first):
        solved = fingering.solve([*first, *phrase], "RH", fixes=fixes)
        return [next(iter(of.values())).finger for of in solved.choices[at - 3 : at + 4]]

    assert near(phrase[2:]) == near(other)


@pytest.mark.parametrize("hand", ["RH", "LH"])
def test_fixes_are_always_kept(hand):
    random = Random(f"fixes {hand}")
    impossible = 0
    for _ in range(300):
        events = passage(random)
        fixes = {}
        for at in random.sample(range(len(events)), 2):
            fixes[at] = {random.choice(events[at].struck): random.randint(1, 5)}
        try:
            solved = fingering.solve(events, hand, fixes=fixes)
        except fingering.Unfixable as exc:
            assert exc.event in fixes
            impossible += 1
            continue
        for at, wanted in fixes.items():
            assert all(solved.choices[at][key].finger == finger for key, finger in wanted.items())
    assert impossible < 150


@pytest.fixture
def fix(run, tmp_path):
    """`pianoize finger` with a fixes file on a scale in quarters over a held chord."""

    def finger(text):
        path = tmp_path / "fixes.txt"
        path.write_text(text, encoding="utf-8")
        right = line_of(C_SCALE, 480, 480)
        left = [(0, 1920, 48, 80), (0, 1920, 52, 80), (0, 1920, 55, 80)]
        return *run(right, left, "--fixes", str(path)), path

    return finger


def test_the_fixes_file_sets_fingers(fix):
    result, _, out, _ = fix("# a comment\n\n1 8 RH E4 4\n  2 4 RH A4 1\n1 0 LH E3 2\n")
    assert result.exit_code == 0, result.output
    fingers = json.loads(out.read_text(encoding="utf-8"))["fingers"]
    by_note = {(f["pitch"], f["hand"]): f["finger"] for f in fingers}
    assert (by_note[64, "right"], by_note[69, "right"], by_note[52, "left"]) == (4, 1, 2)
    assert "fixes: 3 kept\n" in result.stdout


@pytest.mark.parametrize(
    ("text", "line", "said"),
    [
        ("1 8 RH E4", 1, "is not BAR POS HAND NOTE FINGER"),
        ("1 8 XX E4 3", 1, "is not BAR POS HAND NOTE FINGER"),
        ("1 8 RH E4 6", 1, "is not BAR POS HAND NOTE FINGER"),
        ("# first\n1 8 RH F4 3", 2, "no F4 is struck at bar 1 pos 8 by the right hand"),
        ("1 8 LH E4 3", 1, "no E4 is struck at bar 1 pos 8 by the left hand"),
        ("1 8 RH E4 3\n1 8.0 RH E4 2", 2, "line 1 already fixes this note"),
        ("1 0 LH C3 1\n1 0 LH E3 3", 1, "no fingering of the notes struck there has it"),
    ],
)
def test_a_bad_fix_is_named_by_its_line(fix, text, line, said):
    result, _, out, path = fix(text)
    assert result.exit_code == 1
    assert result.output.startswith(f"error: {path}: line {line}: ")
    assert said in result.output
    assert not out.exists()


def test_a_flat_names_the_same_key_as_its_sharp(run, tmp_path):
    fixes = tmp_path / "fixes.txt"
    fixes.write_text("1 0 RH Gb4 3\n", encoding="utf-8")
    result, _, out = run(line_of([66, 68, 70]), [], "--fixes", str(fixes))
    assert result.exit_code == 0, result.output
    assert json.loads(out.read_text(encoding="utf-8"))["fingers"][0]["finger"] == 3


def test_the_fixes_file_is_not_overwritten(run, tmp_path):
    out = tmp_path / "fingering.json"
    out.write_text("1 0 RH C4 1\n", encoding="utf-8")
    result, _, _ = run(line_of([60]), [], "--fixes", str(out))
    assert result.exit_code == 2
    assert out.read_text(encoding="utf-8") == "1 0 RH C4 1\n"
