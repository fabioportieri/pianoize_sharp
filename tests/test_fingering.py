import json
from itertools import pairwise, product

import mido
import pytest
from fingerings import REFERENCE
from typer.testing import CliRunner

from pianoize import fingering, roll
from pianoize.cli import app
from pianoize.fingering import FINGERS, MIRROR, solve

C_SCALE = [60, 62, 64, 65, 67, 69, 71, 72]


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
    return costs + sum(sum(fingering._reach(*a, *b).values()) for a, b in pairwise(pairs))


@pytest.mark.parametrize("passage", REFERENCE, ids=lambda p: f"{p.name} {p.hand}")
def test_a_reference_passage_gets_a_published_fingering(passage):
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


def test_a_chord_is_refused_with_its_place(run):
    result, _, out = run([(0, 480, 60, 80), (1920, 2400, 64, 80), (1920, 2400, 67, 80)], [])
    assert result.exit_code == 1
    assert "bar 2 pos 0: the right hand holds E4 and G4 together" in result.output
    assert not out.exists()


def test_a_note_held_under_the_next_is_refused_past_legato(run):
    # At 120 bpm a tick is 1/960 s: 57 ticks are 59 ms and 58 are 60.4.
    assert run(line_of([60, 62], length=240 + 57), [])[0].exit_code == 0
    assert run(line_of([60, 62], length=240 + 58), [])[0].exit_code == 1
