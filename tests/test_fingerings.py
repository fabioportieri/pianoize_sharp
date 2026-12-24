"""The published fingerings are typed in by hand, so they are checked against each other."""

import pytest
from fingerings import (
    ARPEGGIOS,
    CLASSES,
    HELD_OUT,
    MAJORS,
    MISPRINTS,
    REFERENCE,
    STEPS,
    TRIADS,
    standard,
)

BLACK = {1, 3, 6, 8, 10}


def test_the_sets_are_whole_and_apart():
    # 12 keys x 2 hands: two kinds of scale and two of arpeggio, then the other two kinds of
    # scale, one of them misprinted, and two inversions of each arpeggio. And sixteen exercises.
    assert len(REFERENCE) == 24 * 4 + 10 * 2
    assert len(HELD_OUT) == 24 * 2 - len(MISPRINTS) + 24 * 2 * 2 + 6 * 2
    keys = [(p.hand, p.pitches) for p in REFERENCE + HELD_OUT]
    assert len(set(keys)) == len(keys)


@pytest.mark.parametrize("tonic, scale, hand", sorted(MISPRINTS))
def test_a_misprint_names_a_key_outside_its_scale(tonic, scale, hand):
    with pytest.raises(ValueError):
        standard(tonic, scale, hand)


@pytest.mark.parametrize("tonic", CLASSES)
def test_the_two_sources_agree_on_the_major_scales(tonic):
    for passage in REFERENCE:
        if passage.name == f"{tonic} major":
            up = MAJORS[tonic][passage.hand == "LH"]
            fingers = [int(finger) for finger in up + up[-2::-1]]
            assert passage.takes(fingers), (passage.hand, up)


@pytest.mark.parametrize("scale", STEPS)
def test_no_scale_puts_the_thumb_on_a_black_key(scale):
    for tonic in CLASSES:
        for hand in ("RH", "LH"):
            if (tonic, scale, hand) in MISPRINTS:
                continue
            keys = [(CLASSES[tonic] + step) % 12 for step in STEPS[scale]]
            thumbs = [
                key
                for key, finger in zip(keys, standard(tonic, scale, hand), strict=True)
                if finger == 1
            ]
            assert len(thumbs) == 2
            assert not BLACK & set(thumbs), (tonic, scale, hand)


def test_each_arpeggio_has_one_family():
    for index, quality in enumerate(TRIADS):
        tonics = [tonic for family in ARPEGGIOS for tonic in family[index].split()]
        assert sorted(tonics) == sorted(CLASSES), quality


def test_the_thumb_plays_black_in_an_arpeggio_only_where_it_has_no_white_key():
    for passage in REFERENCE + HELD_OUT:
        if "arpeggio" not in passage.name:
            continue
        for way in passage.accepted:
            thumbs = [p % 12 for p, f in zip(passage.pitches, way, strict=True) if f == "1"]
            if BLACK & set(thumbs):
                assert {p % 12 for p in passage.pitches} <= BLACK, (passage.name, passage.hand)


def test_a_wrong_finger_is_not_taken():
    scale = next(p for p in REFERENCE if p.name == "C major" and p.hand == "RH")
    right = [int(f) for f in "12312341231234543213214321321"]
    assert scale.takes(right)
    assert not scale.takes([1, 2, 3, 4, *right[4:]])
    assert not scale.takes(right[:-1])
