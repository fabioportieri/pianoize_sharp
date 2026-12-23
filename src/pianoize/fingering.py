"""Which finger plays each note of a hand's part: the easiest way through the whole of it, by the
costs of what a pianist avoids. Single-note lines only, so far.

Every rule is written for the right hand. The keyboard's black and white keys mirror each other
around D, so the left hand is reflected there and solved as a right hand."""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

import mido

from . import notes, roll
from .bars import Meter, where
from .melody import pitch_name

FORMAT_VERSION = 1
LEGATO = 0.060  # seconds: a note held no longer than this into the next is not held under it

FINGERS = (1, 2, 3, 4, 5)
MIRROR = 124  # a key and its reflection around D4, 62, add up to this
_BLACK = frozenset({1, 3, 6, 8, 10})

# Distances are between the keys' centres, in average semitones: an octave is 7 white keys, and a
# black key's centre is taken as the line between its white neighbours.
_WHITE = 12 / 7
_PLACES = [0, 0.5, 1, 1.5, 2, 3, 3.5, 4, 4.5, 5, 5.5, 6]  # in white keys, from C

# Table 1 of Parncutt et al., An Ergonomic Model of Keyboard Fingering for Melodic Fragments
# (1997): the spans in semitones from a lower finger to a higher one, which are, in order, the
# least practical, comfortable and relaxed, then the greatest relaxed, comfortable and practical.
# Below 0, the thumb is under the other finger's far side: it has passed under it.
SPANS = {
    (1, 2): (-5, -3, 1, 5, 8, 10),
    (1, 3): (-4, -2, 3, 7, 10, 12),
    (1, 4): (-3, -1, 5, 9, 12, 14),
    (1, 5): (-1, 1, 7, 10, 13, 15),
    (2, 3): (1, 1, 1, 2, 3, 5),
    (2, 4): (1, 1, 3, 4, 5, 7),
    (2, 5): (2, 2, 5, 6, 8, 10),
    (3, 4): (1, 1, 1, 2, 2, 4),
    (3, 5): (1, 1, 3, 4, 5, 7),
    (4, 5): (1, 1, 1, 2, 3, 5),
}

# The costs' weights, whole numbers so that a total never depends on the order it is added in.
# Tuned on tests/fingerings.py's REFERENCE set only.
WEIGHTS = {
    "stretch": 5,  # a semitone past the relaxed span
    "strain": 20,  # and one past the comfortable span, or past the thumb's practical reach, on top
    "cramp": 5,  # a semitone under the relaxed span
    "cross 2": 60,  # the thumb passing finger 2, 3, 4 or 5
    "cross 3": 10,
    "cross 4": 20,
    "cross 5": 200,
    "cross white": 30,  # the finger passed is on a white key: a black one leaves the thumb room
    "cross black": 200,  # the thumb lands on, or leaves, a black key as it passes
    "tangle": 300,  # two fingers crossing without the thumb
    "same": 150,  # one finger on two keys in a row
    "swap": 40,  # another finger on a key struck again
    "thumb": 100,  # the thumb on a black key
    "little": 50,  # finger 5 on a black key
    "weak": 20,  # finger 4
    "habit": 150,  # a finger other than the one a run keeps for its key in every octave
    "home": 300,  # a run's pattern without the thumb on its home key
    "order": 60,  # a scale's pattern that takes its four fingers before its three
}


class FingeringError(ValueError):
    pass


@dataclass(frozen=True)
class Choice:
    pitch: int
    finger: int
    costs: dict[str, int]  # by name, of reaching the note from the one before and playing it
    other: int  # the next best finger for this note, the rest of the line refitted around it
    margin: int  # and how much dearer the whole line is with it


def black(key: int) -> bool:
    return key % 12 in _BLACK


def place(key: int) -> float:
    """Where a key is along the keyboard, in average semitones."""
    octave, pitch_class = divmod(key, 12)
    return (octave * 7 + _PLACES[pitch_class]) * _WHITE


def _add(costs: dict[str, int], name: str, cost: float) -> None:
    if cost := round(cost):
        costs[name] = costs.get(name, 0) + cost


def _play(finger: int, key: int, habit: int | None) -> dict[str, int]:
    costs: dict[str, int] = {}
    if black(key):
        _add(costs, "black", WEIGHTS["thumb"] * (finger == 1) + WEIGHTS["little"] * (finger == 5))
    _add(costs, "weak", WEIGHTS["weak"] * (finger == 4))
    kept = habit is None or (finger != 1 if habit == 0 else finger == habit)
    _add(costs, "habit", WEIGHTS["habit"] * (not kept))
    return costs


def _reach(finger: int, key: int, after: int, to: int) -> dict[str, int]:
    """What it costs to play key `to` with `after`, coming from `key` under `finger`."""
    costs: dict[str, int] = {}
    if to == key:
        _add(costs, "same", WEIGHTS["swap"] * (after != finger))
        return costs
    if after == finger:
        _add(costs, "same", WEIGHTS["same"])
        return costs
    (low, low_key), (high, high_key) = sorted([(finger, key), (after, to)])
    span = place(high_key) - place(low_key)
    under, least, relaxed, loose, most, _ = SPANS[low, high]
    if span < 0 and low == 1:
        cross = WEIGHTS[f"cross {high}"] + WEIGHTS["cross white"] * (not black(high_key))
        _add(costs, "cross", cross + WEIGHTS["cross black"] * black(low_key))
        past = WEIGHTS["stretch"] * max(0, least - span) + WEIGHTS["strain"] * max(0, under - span)
        _add(costs, "stretch", past)
    elif span < 0:
        _add(costs, "tangle", WEIGHTS["tangle"])
    else:
        _add(costs, "cramp", WEIGHTS["cramp"] * max(0, relaxed - span))
        past = WEIGHTS["stretch"] * max(0, span - loose) + WEIGHTS["strain"] * max(0, span - most)
        _add(costs, "stretch", past)
    return costs


def _runs(keys: Sequence[int]) -> list[tuple[int, int, int]]:
    """(first, last, period) of each stretch going one way that repeats at the octave, `period`
    notes later, and goes past what a hand covers in one place: a scale of an octave, or an
    arpeggio of more. Two neighbouring runs share the note they turn on."""
    found = []
    first = 0
    while first < len(keys) - 1:
        up = keys[first + 1] > keys[first]
        last = first
        while last + 1 < len(keys) and keys[last + 1] != keys[last]:
            if (keys[last + 1] > keys[last]) != up:
                break
            last += 1
        line = keys[first : last + 1]
        for period in range(3, 8):
            octaves = [abs(b - a) == 12 for a, b in zip(line, line[period:], strict=False)]
            wide = len(line) > len(FINGERS) or abs(line[-1] - line[0]) > 12
            if octaves and all(octaves) and wide:
                found.append((first, last, period))
                break
        first = max(last, first + 1)
    return found


def _home(cycle: Sequence[int], lowest: int) -> int:
    """The key a run's pattern sets out from: a scale's tonic, its lowest note where that is one,
    or an arpeggio's lowest note."""
    if len(cycle) < 7:
        return lowest % 12
    classes = {key % 12 for key in cycle}

    def scale(tonic: int, steps: tuple[int, ...]) -> bool:
        return classes == {(tonic + step) % 12 for step in steps}

    major = [(0, 2, 4, 5, 7, 9, 11)]
    minors = [(0, 2, 3, 5, 7, 8, 10), (0, 2, 3, 5, 7, 8, 11), (0, 2, 3, 5, 7, 9, 11)]
    tonics = [t for steps in major + minors for t in range(12) if scale(t, steps)]
    return lowest % 12 if lowest % 12 in tonics or not tonics else tonics[0]


def _mirrored_home(cycle: Sequence[int], lowest: int, mirrored: bool) -> int:
    """_home, for keys that may be a left hand's reflection, whose scale is the unreflected one."""
    if not mirrored:
        return _home(cycle, lowest)
    return (MIRROR - _home([MIRROR - key for key in cycle], MIRROR - lowest)) % 12


def _groups(count: int) -> list[tuple[int, ...]]:
    """The ways to finger `count` notes going up as hand positions, each from the thumb."""
    if count == 0:
        return [()]
    shapes = [(1, 2), (1, 2, 3), (1, 2, 4), (1, 2, 3, 4)]
    return [
        shape + rest
        for shape in shapes
        if len(shape) <= count
        for rest in _groups(count - len(shape))
    ]


def _pattern(cycle: Sequence[int], home: int) -> dict[int, int]:
    """The finger for each pitch class of a run, the same in every octave: the easiest to go up
    and down with, given one octave of its keys."""
    count = len(cycle)
    best = None
    for turn in range(count):  # where the first thumb goes
        keys = [cycle[(turn + at) % count] + 12 * ((turn + at) // count) for at in range(count)]
        for fingers in _groups(count):
            octave = [*zip(fingers, keys, strict=True), (1, keys[0] + 12)]
            cost = sum(sum(_play(f, key, None).values()) for f, key in octave[:-1])
            for (f, key), (g, to) in pairwise(octave):
                cost += sum(_reach(f, key, g, to).values()) + sum(_reach(g, to, f, key).values())
            thumbs = [key % 12 for f, key in octave[:-1] if f == 1]
            # Pianists set out from the home key with the thumb, and take a scale's three fingers
            # before its four. Neither is a matter of comfort.
            if not black(home) or all(black(key) for key in cycle):
                cost += WEIGHTS["home"] * (home not in thumbs)
                if home in thumbs and len(thumbs) > 1:
                    second = thumbs[(thumbs.index(home) + 1) % len(thumbs)]
                    classes = [key % 12 for key in keys]
                    steps = (classes.index(second) - classes.index(home)) % count
                    cost += WEIGHTS["order"] * (steps > count / 2)
            found = cost, fingers, {key % 12: f for f, key in octave[:-1]}
            if best is None or found[:2] < best[:2]:
                best = found
    return best[2]


def _habits(keys: Sequence[int], mirrored: bool) -> list[int | None]:
    """The finger each note of a run has by its pattern, and None elsewhere. A run's ends are left
    free where no thumb has to pass: on its highest note, and below its lowest thumb, where 0
    stands for any finger but the thumb."""
    habits: list[int | None] = [None] * len(keys)
    for first, last, period in _runs(keys):
        up = sorted(range(first, last + 1), key=lambda at: keys[at])
        cycle = [keys[at] for at in up[:period]]
        fingers = _pattern(cycle, _mirrored_home(cycle, keys[up[0]], mirrored))
        thumbs = [at for at in up if fingers[keys[at] % 12] == 1]
        for at in up[:-1]:
            habits[at] = fingers[keys[at] % 12] if keys[at] >= keys[thumbs[0]] else 0
    return habits


def solve(pitches: Sequence[int], hand: str) -> list[Choice]:
    """The cheapest fingering of a line of single notes in one hand, RH or LH. Of two equally
    cheap, the one whose first differing note has the lower finger."""
    if not pitches:
        return []
    mirrored = hand == "LH"
    keys = [MIRROR - pitch for pitch in pitches] if mirrored else list(pitches)
    habits = _habits(keys, mirrored)

    def costs(at: int, before: int, finger: int) -> dict[str, int]:
        """Of the note at `at` with `finger`, the note before it played with `before`."""
        reach = _reach(before, keys[at - 1], finger, keys[at]) if at else {}
        return reach | _play(finger, keys[at], habits[at])

    steps = [
        {(f, g): sum(costs(at, f, g).values()) for f in FINGERS for g in FINGERS}
        for at in range(len(keys))
    ]
    # The cheapest way to each note's finger, and from it to the end.
    ahead = [{g: steps[0][g, g] for g in FINGERS}]
    for step in steps[1:]:
        ahead.append({g: min(ahead[-1][f] + step[f, g] for f in FINGERS) for g in FINGERS})
    behind = [dict.fromkeys(FINGERS, 0)]
    for step in reversed(steps[1:]):
        behind.append({f: min(step[f, g] + behind[-1][g] for g in FINGERS) for f in FINGERS})
    behind.reverse()

    total = min(ahead[-1].values())
    choices: list[Choice] = []
    spent = 0
    for at, pitch in enumerate(pitches):
        before = choices[-1].finger if choices else None
        finger = next(
            g for g in FINGERS if spent + steps[at][before or g, g] + behind[at][g] == total
        )
        spent += steps[at][before or finger, finger]
        whole = {g: ahead[at][g] + behind[at][g] for g in FINGERS if g != finger}
        other = min(whole, key=lambda g: (whole[g], g))
        paid = costs(at, before or finger, finger)
        choices.append(Choice(pitch, finger, paid, other, whole[other] - total))
    return choices


@dataclass(frozen=True)
class Fingered:
    hand: str  # RH | LH
    note: notes.Note
    choice: Choice


def _line(played: list[notes.Note], hand: str, meter: Meter) -> list[int]:
    """The pitches of a hand that plays one note at a time; any other is refused, at the first
    place it plays more."""
    for before, note in pairwise(played):
        if before.offset - note.onset > LEGATO:
            names = f"{pitch_name(before.pitch)} and {pitch_name(note.pitch)}"
            raise FingeringError(
                f"{where(meter, note.on_tick)}: the {roll.HANDS[hand]} hand holds {names} "
                "together; only single notes can be fingered so far"
            )
    return [note.pitch for note in played]


def finger(midi: mido.MidiFile, meter: Meter) -> list[Fingered]:
    """Every note of a two-hand MIDI with its finger, in the order roll.export writes them."""
    found = []
    for hand, index in roll.hand_tracks(midi).items():
        played = notes.read(midi, tracks=[index])
        choices = solve(_line(played, hand, meter), hand)
        found += [Fingered(hand, *pair) for pair in zip(played, choices, strict=True)]
    # The export's own rounding, so that its ties fall the same way.
    found.sort(key=lambda f: (round(f.note.onset, 6), f.note.pitch, roll.HANDS[f.hand]))
    return found


def dump(fingered: list[Fingered]) -> str:
    """The fingers as JSON, one a line. The list isn't named `notes`, which is how the viewer's
    picker knows an arrangement."""
    lines = ",\n".join(
        json.dumps(
            {
                "pitch": f.note.pitch,
                "hand": roll.HANDS[f.hand],
                "on": round(f.note.onset, 6),
                "finger": f.choice.finger,
            }
        )
        for f in fingered
    )
    header = f'{{"format_version": {FORMAT_VERSION}, "fingers": ['
    return f"{header}\n{lines}\n]}}\n" if lines else f"{header}\n]}}\n"


def explain(fingered: Fingered, meter: Meter) -> str:
    """`bar 3 pos 4  RH  F4  1  next 4 (+35)  cross 40, stretch 3`: the finger, the next best one
    with what the whole line would cost more by it, and what this note costs."""
    choice = fingered.choice
    costs = ", ".join(f"{name} {cost}" for name, cost in choice.costs.items()) or "no cost"
    return (
        f"{where(meter, fingered.note.on_tick)}  {fingered.hand}  {pitch_name(choice.pitch)}  "
        f"{choice.finger}  next {choice.other} (+{choice.margin})  {costs}"
    )
