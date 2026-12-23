from itertools import pairwise, product

import pytest
from fingerings import REFERENCE

from pianoize import fingering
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
    # None is a scale of an octave: C major reflects to C minor, whose home key is another.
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
