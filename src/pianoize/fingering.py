"""Which finger plays each note of a hand's part: the easiest way through the whole of it, by the
costs of what a pianist avoids.

Every rule is written for the right hand. The keyboard's black and white keys mirror each other
around D, so the left hand is reflected there and solved as a right hand."""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from functools import lru_cache
from itertools import combinations, groupby, pairwise

import mido

from . import notes, roll
from .arrangement import pitch_class
from .bars import Meter, position, where
from .melody import pitch_name

FORMAT_VERSION = 1
LEGATO = 0.060  # seconds: a note held no longer than this into the next is not held under it

REST = 500  # milliseconds free: the hand goes wherever it likes
FAST = 150  # milliseconds: a key struck again sooner is easier with another finger
FREE = -1  # in place of a run's finger for a key: any, though the note is the run's
LEAP = 7  # semitones: from here on a line may leap, not reach
REPEAT = 8  # events: a shorter passage that comes again is no repeat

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

# The hand's reach against the table's, on its greatest spans: the paper takes about 0.9 for a
# small hand, and a large one is taken as far the other way.
SIZES = {"small": 0.9, "medium": 1.0, "large": 1.1}

# What breaking a hard rule counts, past any sum of the costs: a held key let go before its end,
# and, worse, struck keys further apart than their two fingers reach.
LET_GO = 10**9
TOO_WIDE = 2 * 10**9

# The costs' weights, whole numbers so that a total never depends on the order it is added in.
# Tuned on tests/fingerings.py's REFERENCE set only, a chord's on its major triads.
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
    "swap": 40,  # another finger on a key struck again, or the same one on a fast repeat
    "leap": 120,  # the hand taken off the keys to land elsewhere
    "leap far": 3,  # and each semitone it goes
    "repeat": 60,  # a finger other than the one a passage had the first time
    "thumb": 100,  # the thumb on a black key
    "little": 50,  # finger 5 on a black key
    # In a chord the hand is set before it plays: it lies further in, over the black keys, and
    # fingers curled up cost it less than fingers spread.
    "chord thumb": 5,
    "chord little": 5,
    "chord weak": 20,
    "chord stretch": 10,
    "chord cramp": 1,
    "cover": 200,  # one finger across two neighbouring keys
    "shift": 4,  # each semitone the hand moves along the keys between two notes outside a run
    "weak": 2,  # finger 4, under a hand that stays where it is
    "run weak": 20,  # and in a run, where the pattern may go without it
    "habit": 150,  # a finger other than the one a run keeps for its key in every octave
    "home": 300,  # a run's pattern without the thumb on its home key
    "order": 60,  # a scale's pattern that takes its four fingers before its three
}


class FingeringError(ValueError):
    pass


class Uncoverable(FingeringError):
    """An event with more keys than fingers can cover."""

    def __init__(self, event: int, keys: int) -> None:
        super().__init__(f"event {event} has {keys} keys")
        self.event = event
        self.keys = keys


class Unfixable(FingeringError):
    """An event none of whose fingerings has the fingers fixed for it."""

    def __init__(self, event: int) -> None:
        super().__init__(f"event {event} can't be fingered as fixed")
        self.event = event


class FixError(FingeringError):
    """A line of the fixes file that can't be followed."""


@dataclass(frozen=True)
class Choice:
    pitch: int
    finger: int
    costs: dict[str, int]  # by name, of reaching the note from those before and playing it
    # The next best finger for this note, the rest of the part refitted around it, and how much
    # dearer the whole part is with it. None and 0 where any other finger breaks a hard rule.
    other: int | None
    margin: int


@dataclass(frozen=True)
class Event:
    """The keys a hand strikes together and those it still holds, each from the lowest."""

    struck: tuple[int, ...]
    held: tuple[int, ...] = ()
    rest: int = 0  # milliseconds since the hand let go of the keys it has left
    since: int = REST  # milliseconds since the event before
    step: int = 0  # ticks since the event before


# An event's fingering: a finger for each key that sounds, from the lowest; 0 where a held key has
# been let go.
State = tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class Solution:
    choices: list[dict[int, Choice]]  # of each event's struck keys, by pitch
    strained: dict[int, list[str]]  # by event, the hard rules no fingering could keep


def black(key: int) -> bool:
    return key % 12 in _BLACK


def place(key: int) -> float:
    """Where a key is along the keyboard, in average semitones."""
    octave, pitch_class = divmod(key, 12)
    return (octave * 7 + _PLACES[pitch_class]) * _WHITE


def _add(costs: dict[str, int], name: str, cost: float) -> None:
    if cost := round(cost):
        costs[name] = costs.get(name, 0) + cost


def _play(finger: int, key: int, habit: int | None, chord: bool = False) -> dict[str, int]:
    costs: dict[str, int] = {}
    if black(key) and finger in (1, 5):
        name = "thumb" if finger == 1 else "little"
        _add(costs, "black", WEIGHTS[f"chord {name}" if chord else name])
    weak = "chord weak" if chord else "weak" if habit is None else "run weak"
    _add(costs, "weak", WEIGHTS[weak] * (finger == 4))
    kept = habit in (None, FREE) or (finger != 1 if habit == 0 else finger == habit)
    _add(costs, "habit", WEIGHTS["habit"] * (not kept))
    return costs


def _spread(low: int, high: int, span: float, size: float, chord: bool = False) -> dict[str, int]:
    """What it costs to have two fingers `span` apart, the lower finger on the lower key, one
    after the other or, in a chord, together."""
    costs: dict[str, int] = {}
    cramp, stretch = ("chord cramp", "chord stretch") if chord else ("cramp", "stretch")
    _, _, relaxed, loose, most, _ = SPANS[low, high]
    _add(costs, "cramp", WEIGHTS[cramp] * max(0, relaxed - span))
    past = WEIGHTS[stretch] * max(0, span - loose * size)
    _add(costs, "stretch", past + WEIGHTS["strain"] * max(0, span - most * size))
    return costs


def _connect(finger: int, key: int, after: int, to: int, size: float) -> dict[str, int]:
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
    under, least, *_ = SPANS[low, high]
    if span < 0 and low == 1:
        cross = WEIGHTS[f"cross {high}"] + WEIGHTS["cross white"] * (not black(high_key))
        _add(costs, "cross", cross + WEIGHTS["cross black"] * black(low_key))
        past = WEIGHTS["stretch"] * max(0, least - span) + WEIGHTS["strain"] * max(0, under - span)
        _add(costs, "stretch", past)
    elif span < 0:
        _add(costs, "tangle", WEIGHTS["tangle"])
    else:
        return _spread(low, high, span, size)
    return costs


def _far(finger: int, key: int, after: int, to: int, weight: str = "leap far") -> int:
    """What it costs to take the hand as far as it goes, its fingers a white key apart."""
    moved = place(to) - place(key) - (after - finger) * _WHITE
    return round(WEIGHTS[weight] * abs(moved))


@lru_cache(maxsize=1 << 16)
def _reach(finger: int, key: int, after: int, to: int, size: float = 1.0) -> dict[str, int]:
    """_connect, or a leap where that is cheaper."""
    costs = _connect(finger, key, after, to, size)
    if abs(to - key) >= LEAP:
        leap = WEIGHTS["leap"] + _far(finger, key, after, to)
        if leap < sum(costs.values()):
            return {"leap": leap}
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
            cost = sum(sum(_play(f, key, FREE).values()) for f, key in octave[:-1])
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
    free where no thumb has to pass: on its highest note, FREE, and below its lowest thumb, where 0
    stands for any finger but the thumb."""
    habits: list[int | None] = [None] * len(keys)
    for first, last, period in _runs(keys):
        up = sorted(range(first, last + 1), key=lambda at: keys[at])
        cycle = [keys[at] for at in up[:period]]
        fingers = _pattern(cycle, _mirrored_home(cycle, keys[up[0]], mirrored))
        thumbs = [at for at in up if fingers[keys[at] % 12] == 1]
        for at in up[:-1]:
            habits[at] = fingers[keys[at] % 12] if keys[at] >= keys[thumbs[0]] else 0
        habits[up[-1]] = FREE
    return habits


def _covers(finger: int, low: int, high: int) -> bool:
    """Whether a finger can lie across two keys: the thumb or the little finger, on neighbours of
    one colour."""
    neighbours = abs(place(high) - place(low) - _WHITE) < 1e-9
    return finger in (1, 5) and black(low) == black(high) and neighbours


def _states(event: Event) -> list[State]:
    """Every fingering of an event with its fingers in the keys' order, those with the lower
    fingers on its struck keys first."""
    found: list[State] = [()]
    for key in sorted(event.struck + event.held):
        grown = []
        for state in found:
            down = [(k, f) for k, f in state if f]
            last_key, last = down[-1] if down else (None, 0)
            grown += [(*state, (key, finger)) for finger in range(last + 1, 6)]
            if key in event.held:
                grown.append((*state, (key, 0)))
            elif (
                last_key in event.struck
                and _covers(last, last_key, key)
                and sum(finger == last for _, finger in down) == 1
            ):
                grown.append((*state, (key, last)))
        found = grown

    def order(state: State) -> tuple:
        struck = tuple(finger for key, finger in state if key in event.struck)
        return struck, state

    return sorted(found, key=order)


def _apart(low: tuple[int, int], high: tuple[int, int], size: float) -> bool:
    """Whether two keys are further apart, or nearer, than their two fingers go."""
    (low_key, first), (high_key, second) = low, high
    if first == second:
        return False
    under, *_, most = SPANS[first, second]
    span = place(high_key) - place(low_key)
    return high_key - low_key < under or span > most * size + 1e-9


def _pairs(event: Event, state: State) -> list[tuple[tuple[int, int], tuple[int, int]]]:
    """The pairs of fingers down that a struck key brings together."""
    down = [(key, finger) for key, finger in state if finger]
    return [
        (low, high)
        for low, high in combinations(down, 2)
        if low[0] in event.struck or high[0] in event.struck
    ]


def _shape(
    event: Event, state: State, habit: int | None, size: float, first: dict[int, int] | None = None
) -> dict[int, dict[str, int]]:
    """What an event's fingering costs by itself, by struck key, `first` being the fingers of a
    passage's first time. A pair's cost is the higher
    key's, or the struck one's where the other is held."""
    down = [(key, finger) for key, finger in state if finger]
    costs = {
        key: _play(finger, key, habit, len(down) > 1) for key, finger in down if key in event.struck
    }
    near = {*pairwise(down), (down[0], down[-1])}
    for low, high in _pairs(event, state):
        payer = costs[high[0] if high[0] in event.struck else low[0]]
        if low[1] == high[1]:
            _add(payer, "cover", WEIGHTS["cover"])
        elif (low, high) in near:
            # In semitones: a chord's fingers are the same in every key, though a fourth with a
            # black key can be no wider than a third.
            span = high[0] - low[0]
            for name, cost in _spread(low[1], high[1], span, size, chord=True).items():
                _add(payer, name, cost)
    for key in costs if first else ():
        _add(costs[key], "repeat", WEIGHTS["repeat"] * (dict(state)[key] != first[key]))
    return costs


@lru_cache(maxsize=1 << 16)
def _arrive(
    left: State, finger: int, key: int, struck: int, rest: int, size: float, free: bool = True
) -> dict[str, int]:
    """What it costs to strike a key, one of `struck` together, after the keys the hand has left:
    the mean over them, shared among the keys struck, and less the longer the hand has been free.
    A finger that alone goes on to another key costs what it does by itself. From chord to chord
    the hand moves as a whole, each finger with it, at no cost. Between two single notes it stays
    where it is if it can, unless a run's pattern, not `free`, takes it on."""
    if struck > 2 and len(left) > 2:
        return {}
    own = [(to, before) for to, before in left if before == finger] if struck == 1 else []
    from_keys = own or left
    costs: dict[str, int] = {}
    for before_key, before in from_keys:
        # After a rest the hand is put down anew: nothing is passed or stretched to.
        placed = {"move": _far(before, before_key, finger, key)}
        reached = placed if rest >= REST else _reach(before, before_key, finger, key, size)
        for name, cost in reached.items():
            costs[name] = costs.get(name, 0) + cost
        if free and struck == len(left) == 1 and reached is not placed and "leap" not in reached:
            _add(costs, "shift", _far(before, before_key, finger, key, "shift"))
    share = 100 * len(from_keys) * struck
    tied = max(10, 100 - 100 * rest // REST)  # a tenth is left, to choose by
    return {name: cost * tied // share for name, cost in costs.items() if cost * tied >= share}


def _again(event: Event, before: int, finger: int) -> dict[str, int]:
    """What it costs to strike a key again: with another finger, or, fast, with the same one."""
    dear = (before == finger) if event.since < FAST else (before != finger)
    return {"same": WEIGHTS["swap"]} if dear else {}


def _moves(
    event: Event, before: State, state: State, habit: int | None, size: float
) -> dict[int, dict[str, int]]:
    """What reaching an event's struck keys costs from the fingering before it, by key. The fingers
    that hold their keys pay nothing."""
    kept = {key for key, finger in state if finger and key in event.held}
    left = tuple((key, finger) for key, finger in before if finger and key not in kept)
    were = dict(left)
    costs = {}
    for key, finger in state:
        if key in event.struck:
            if key in were:
                costs[key] = _again(event, were[key], finger)
            elif left:
                free = habit is None
                costs[key] = _arrive(left, finger, key, len(event.struck), event.rest, size, free)
            else:
                costs[key] = {}
    return costs


def _let_go(event: Event, before: State, state: State) -> list[int] | None:
    """The held keys a fingering lets go, or None where it changes a held key's finger."""
    fingers = dict(before)
    released = []
    for key, finger in state:
        if key in event.held and finger != fingers[key]:
            if finger:
                return None
            released.append(key)
    return released


def _sum(costs: dict[int, dict[str, int]]) -> int:
    return sum(sum(of.values()) for of in costs.values())


def _mirror(event: Event) -> Event:
    def reflect(keys: tuple[int, ...]) -> tuple[int, ...]:
        return tuple(sorted(MIRROR - key for key in keys))

    return replace(event, struck=reflect(event.struck), held=reflect(event.held))


def _line_habits(events: Sequence[Event], mirrored: bool) -> list[int | None]:
    """_habits, for each stretch of single notes with nothing held and no rest."""
    habits: list[int | None] = []
    line: list[int] = []
    for event in events:
        single = len(event.struck) == 1 and not event.held
        if not single or event.rest >= REST:
            habits += _habits(line, mirrored)
            line = []
        if single:
            line.append(event.struck[0])
        else:
            habits.append(None)
    return habits + _habits(line, mirrored)


def repeats(events: Sequence[Event]) -> dict[int, int]:
    """The events of every passage that comes again, keys and rhythm the same, each with its place
    in the first time."""
    firsts: dict[tuple, int] = {}
    found: dict[int, int] = {}
    for start in range(len(events) - REPEAT + 1):
        window = events[start : start + REPEAT]
        # How a passage is reached is not part of it.
        steps = tuple(event.step for event in window[1:])
        passage = tuple((event.struck, event.held) for event in window), steps
        first = firsts.setdefault(passage, start)
        if first != start:
            for at in range(REPEAT):
                found.setdefault(start + at, first + at)
    # A first time may be a repeat itself, where a figure goes on and on.
    for at, first in sorted(found.items()):
        found[at] = found.get(first, first)
    return found


def cost(events: Sequence[Event], fingers: Sequence[dict[int, int]], hand: str) -> int:
    """What a given fingering of a medium hand's part costs, each event's struck keys with their
    fingers, where it breaks no hard rule."""
    mirrored = hand == "LH"
    if mirrored:
        events = [_mirror(event) for event in events]
        fingers = [{MIRROR - key: finger for key, finger in of.items()} for of in fingers]
    paid = 0
    before: State = ()
    for event, struck, habit in zip(events, fingers, _line_habits(events, mirrored), strict=True):
        state = tuple(sorted(({key: dict(before)[key] for key in event.held} | struck).items()))
        paid += _sum(_shape(event, state, habit, 1.0)) + _sum(
            _moves(event, before, state, habit, 1.0)
        )
        before = state
    return paid


Ways = tuple[list[dict[State, int]], list[dict[tuple[State, State], int]], list[dict[State, int]]]


def _ways(
    keys: Sequence[Event],
    states: list[list[State]],
    habits: list[int | None],
    known: list[dict[int, int] | None],
    size: float,
) -> Ways | None:
    """What each event's fingerings cost by themselves, what each costs to reach from the event
    before's, and the cheapest way to each from the start. None where no way leads through."""
    alone: list[dict[State, int]] = []
    moves: list[dict[tuple[State, State], int]] = []
    ahead: list[dict[State, int]] = []
    for event, found, habit, first in zip(keys, states, habits, known, strict=True):
        shapes = {
            state: _sum(_shape(event, state, habit, size, first))
            + TOO_WIDE * sum(_apart(low, high, size) for low, high in _pairs(event, state))
            for state in found
        }
        step: dict[tuple[State, State], int] = {}
        best: dict[State, int] = {} if ahead else dict(shapes)
        for before, spent in ahead[-1].items() if ahead else ():
            for state in found:
                released = _let_go(event, before, state)
                if released is None:
                    continue
                moved = _sum(_moves(event, before, state, habit, size)) + LET_GO * len(released)
                step[before, state] = moved
                whole = spent + moved + shapes[state]
                best[state] = min(best.get(state, whole), whole)
        if not best:
            return None
        alone.append(shapes)
        moves.append(step)
        ahead.append(best)
    return alone, moves, ahead


def solve(
    events: Sequence[Event],
    hand: str,
    size: str = "medium",
    fixes: dict[int, dict[int, int]] | None = None,
) -> Solution:
    """The cheapest fingering of one hand's part, RH or LH, by a hand of SIZES, a passage that
    comes again fingered as the first time where that isn't dear. `fixes` are the fingers struck
    keys must have, by event and pitch; the notes near one in a repeat follow it, not the first
    time."""
    fixes = fixes or {}
    solution = _solve(events, hand, size, {}, fixes)
    again = repeats(events)
    if not again:
        return solution
    # The first time keeps its fingers too, or it could move away from what the rest follow.
    firsts = again | {first: first for first in again.values()}
    fingers = {
        at: {key: choice.finger for key, choice in solution.choices[first].items()}
        for at, first in firsts.items()
        if at == first or not any(abs(at - fixed) < REPEAT for fixed in fixes)
    }
    return _solve(events, hand, size, fingers, fixes)


def _solve(
    events: Sequence[Event],
    hand: str,
    size: str,
    firsts: dict[int, dict[int, int]],
    fixes: dict[int, dict[int, int]],
) -> Solution:
    """The cheapest fingering of one hand's part, RH or LH, by a hand of SIZES. Of two equally
    cheap, the one whose first differing event has the lower fingers, from the thumb's side. Where
    no fingering keeps the hard rules, the fewest are broken, and named."""
    if not events:
        return Solution([], {})
    mirrored = hand == "LH"
    reach = SIZES[size]
    keys = [_mirror(event) for event in events] if mirrored else list(events)
    habits = _line_habits(keys, mirrored)
    known = [firsts.get(at) for at in range(len(keys))]
    if mirrored:
        known = [of and {MIRROR - key: finger for key, finger in of.items()} for of in known]
    states = [_states(event) for event in keys]
    for at, found in enumerate(states):
        if not any(all(finger for _, finger in state) for state in found):
            raise Uncoverable(at, len(keys[at].struck + keys[at].held))
    for at, wanted in fixes.items():
        fixed = {(MIRROR - key if mirrored else key, finger) for key, finger in wanted.items()}
        states[at] = [state for state in states[at] if fixed <= set(state)]
        if not states[at]:
            raise Unfixable(at)

    # A broken rule outweighs every cost, so where a way through keeps them all, the fingerings
    # that break one can't be on the cheapest and are left out.
    clean = [
        [
            state
            for state in found
            if all(finger for _, finger in state)
            and not any(_apart(low, high, reach) for low, high in _pairs(event, state))
        ]
        for event, found in zip(keys, states, strict=True)
    ]
    given = habits, known, reach
    alone, moves, ahead = _ways(keys, clean, *given) or _ways(keys, states, *given)
    behind = [dict.fromkeys(states[-1], 0)]
    for at in range(len(keys) - 1, 0, -1):
        best = {}
        for (before, state), moved in moves[at].items():
            if state in behind[-1]:
                whole = moved + alone[at][state] + behind[-1][state]
                best[before] = min(best.get(before, whole), whole)
        behind.append(best)
    behind.reverse()

    total = min(ahead[-1].values())
    choices: list[dict[int, Choice]] = []
    strained: dict[int, list[str]] = {}
    spent = 0
    before: State = ()
    for at, event in enumerate(keys):

        def paid(state: State, at: int = at, before: State = before) -> int | None:
            move = moves[at].get((before, state)) if at else 0
            return None if move is None else move + alone[at][state]

        state = next(
            state
            for state in states[at]
            if state in ahead[at]
            and state in behind[at]
            and paid(state) is not None
            and spent + paid(state) + behind[at][state] == total
        )
        spent += paid(state)
        fingers = dict(state)
        shape = _shape(event, state, habits[at], reach, known[at])
        move = _moves(event, before, state, habits[at], reach)
        chosen = {}
        for key in event.struck:
            others = [
                (ahead[at][other] + behind[at][other] - total, dict(other)[key])
                for other in ahead[at]
                if other in behind[at] and dict(other)[key] != fingers[key]
            ]
            margin, other = min(others, default=(LET_GO, None))
            if margin >= LET_GO:
                margin, other = 0, None
            costs = dict(move[key])
            for name, more in shape[key].items():
                _add(costs, name, more)
            pitch = MIRROR - key if mirrored else key
            chosen[pitch] = Choice(pitch, fingers[key], costs, other, margin)
        choices.append(chosen)
        broken = _broken(event, before, state, reach, mirrored)
        if broken:
            strained[at] = broken
        before = state
    return Solution(choices, strained)


def _broken(event: Event, before: State, state: State, size: float, mirrored: bool) -> list[str]:
    """The hard rules an event's fingering breaks, in words."""

    def name(key: int) -> str:
        return pitch_name(MIRROR - key if mirrored else key)

    found = [f"lets go of {name(key)} early" for key in _let_go(event, before, state) or []]
    for low, high in _pairs(event, state):
        if _apart(low, high, size):
            (first, a), (second, b) = (high, low) if mirrored else (low, high)
            found.append(f"stretches from {name(first)} to {name(second)} with {a} and {b}")
    return found


@dataclass(frozen=True)
class Fingered:
    hand: str  # RH | LH
    note: notes.Note
    choice: Choice


@dataclass(frozen=True)
class Strain:
    hand: str  # RH | LH
    tick: int
    detail: str


def events(played: Sequence[notes.Note]) -> list[tuple[int, Event]]:
    """A hand's notes by the tick they are struck at, with the keys still held there and the time
    the hand has had."""
    found: list[tuple[int, Event]] = []
    down: list[notes.Note] = []
    now = 0.0
    for tick, group in groupby(sorted(played, key=lambda n: n.on_tick), key=lambda n: n.on_tick):
        struck = list(group)
        before, now = now, struck[0].onset
        keys = tuple(sorted({note.pitch for note in struck}))
        still = [note for note in down if note.offset - now > LEGATO]
        event = Event(keys, tuple(sorted({note.pitch for note in still} - set(keys))))
        if found:
            left = max((note.offset for note in down if note not in still), default=now)
            event = replace(
                event,
                rest=max(0, round(1000 * (now - left))),
                since=round(1000 * (now - before)),
                step=tick - found[-1][0],
            )
        found.append((tick, event))
        down = still + struck
    return found


@dataclass(frozen=True)
class Fix:
    """A line of the fixes file: the finger a note must have."""

    line: int
    bar: int
    sixteenths: float
    hand: str  # RH | LH
    pitch: int
    finger: int


_FIX = re.compile(r"(\d+)\s+(\d+(?:\.\d+)?)\s+(RH|LH)\s+([A-G])([#b]?)(\d)\s+([1-5])")


def parse_fixes(text: str) -> list[Fix]:
    """The fixes, one a line, `12 4 RH F#5 3`: the place as `bar 12 pos 4` is printed, the hand,
    the note and its finger. A line that starts with # is a comment."""
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = _FIX.fullmatch(line)
        if match is None:
            raise FixError(
                f"line {number}: {line!r} is not BAR POS HAND NOTE FINGER, as in 12 4 RH F#5 3"
            )
        bar, sixteenths, hand, letter, accidental, octave, finger = match.groups()
        # From the letter, so that Cb4 is the key under C4.
        shift = {"#": 1, "b": -1, "": 0}[accidental]
        pitch = pitch_class(letter, "") + shift + 12 * (int(octave) + 1)
        found.append(Fix(number, int(bar), float(sixteenths), hand, pitch, int(finger)))
    return found


def _placed(
    fixes: Sequence[Fix], hand: str, timed: list[tuple[int, Event]], meter: Meter
) -> dict[int, dict[int, Fix]]:
    """One hand's fixes, by event and pitch."""
    places = [position(meter, tick) for tick, _ in timed]
    placed: dict[int, dict[int, Fix]] = {}
    for fix in fixes:
        if fix.hand != hand:
            continue
        # A place is printed to six digits.
        at = next(
            (
                at
                for at, (bar, sixteenths) in enumerate(places)
                if bar == fix.bar
                and abs(sixteenths - fix.sixteenths) < 0.01
                and fix.pitch in timed[at][1].struck
            ),
            None,
        )
        if at is None:
            raise FixError(
                f"line {fix.line}: no {pitch_name(fix.pitch)} is struck at bar {fix.bar} "
                f"pos {fix.sixteenths:g} by the {roll.HANDS[hand]} hand"
            )
        before = placed.setdefault(at, {}).setdefault(fix.pitch, fix)
        if before is not fix:
            raise FixError(f"line {fix.line}: line {before.line} already fixes this note")
    return placed


def finger(
    midi: mido.MidiFile, meter: Meter, size: str = "medium", fixes: Sequence[Fix] = ()
) -> tuple[list[Fingered], list[Strain]]:
    """Every note of a two-hand MIDI with its finger, in the order roll.export writes them, and
    the places where a hand can't keep every hard rule, in time order."""
    found = []
    strains = []
    for hand, index in roll.hand_tracks(midi).items():
        played = notes.read(midi, tracks=[index])
        timed = events(played)
        ticks = [tick for tick, _ in timed]
        placed = _placed(fixes, hand, timed, meter)
        wanted = {at: {key: fix.finger for key, fix in of.items()} for at, of in placed.items()}
        try:
            solved = solve([event for _, event in timed], hand, size, wanted)
        except Unfixable as exc:
            lines = sorted(fix.line for fix in placed[exc.event].values())
            also = f", with line {', '.join(map(str, lines[1:]))}" if lines[1:] else ""
            raise FixError(
                f"line {lines[0]}: no fingering of the notes struck there has it{also}"
            ) from exc
        except Uncoverable as exc:
            raise FingeringError(
                f"{where(meter, ticks[exc.event])}: the {roll.HANDS[hand]} hand holds {exc.keys} "
                "keys, more than its fingers can cover"
            ) from exc
        choices = dict(zip(ticks, solved.choices, strict=True))
        found += [Fingered(hand, note, choices[note.on_tick][note.pitch]) for note in played]
        strains += [
            Strain(hand, ticks[at], detail)
            for at, details in solved.strained.items()
            for detail in details
        ]
    # The export's own rounding, so that its ties fall the same way.
    found.sort(key=lambda f: (round(f.note.onset, 6), f.note.pitch, roll.HANDS[f.hand]))
    strains.sort(key=lambda s: s.tick)
    return found, strains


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


def check(text: str, exported: Sequence[dict]) -> None:
    """Whether a fingering JSON is of the notes roll.export gives, in their order."""
    try:
        data = json.loads(text)
        version, fingers = data["format_version"], data["fingers"]
        found = [(f["pitch"], f["hand"], f["on"]) for f in fingers]
        chosen = [f["finger"] for f in fingers]
    except (ValueError, KeyError, TypeError) as exc:
        raise FingeringError("not a fingering JSON, as pianoize finger writes it") from exc
    if version != FORMAT_VERSION:
        raise FingeringError(f"format_version {version}, this pianoize reads {FORMAT_VERSION}")
    if found != [(n["pitch"], n["hand"], n["on"]) for n in exported]:
        raise FingeringError("its notes are not this MIDI's; run pianoize finger on it again")
    if any(finger not in FINGERS for finger in chosen):
        raise FingeringError("a finger is not a number from 1 to 5")


def explain(fingered: Fingered, meter: Meter) -> str:
    """`bar 3 pos 4  RH  F4  1  next 4 (+35)  cross 40, stretch 3`: the finger, the next best one
    with what the whole line would cost more by it, and what this note costs."""
    choice = fingered.choice
    costs = ", ".join(f"{name} {cost}" for name, cost in choice.costs.items()) or "no cost"
    other = f"next {choice.other} (+{choice.margin})" if choice.other else "no other"
    return (
        f"{where(meter, fingered.note.on_tick)}  {fingered.hand}  {pitch_name(choice.pitch)}  "
        f"{choice.finger}  {other}  {costs}"
    )
