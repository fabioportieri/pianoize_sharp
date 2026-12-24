"""Published fingerings the fingering search is judged by, as passages with the fingers accepted
for each note.

MIAMI: Prof. Escandon's charts, on a University of Miami page,
https://www.cs.miami.edu/home/burt/music/finger-charts.html: where the fourth finger goes in each
major and minor scale, and the arpeggios with their inversions.
MANSFIELD: the piano handout for new students of Commonwealth University-Mansfield,
https://commonwealthu.edu/documents/music-piano-handout-new-students-mansfield: the major scales
over two octaves, and the root position arpeggios.
PIANOTE: https://www.pianote.com/blog/?p=1264, a triad's inversions.
GUIDE: https://pianoguidelessons.com/?p=4136, a triad's inversions and an octave chord.
PIANOCHORD: https://pianochord.org/c7.html and f7.html, seventh chords in root position.
HANON: the first exercises of The Virtuoso Pianist (1873), five keys under a hand that moves up a
step each bar. The notes' order is the book's; the fingers follow from one for each key, as
checked against https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=2037, on 2026-12-24.
The rest were read on 2026-12-23.

The sources finger one shape under the hand in two ways: the right hand plays B D F# with 1-2-3
and D F Bb with 1-2-4, the same distances and the same colours of key. Where they do, for either
hand, both are accepted wherever the shape comes; see `_shapes`.

REFERENCE is what the rules may be tuned on. HELD_OUT is only ever looked at to judge them."""

from collections.abc import Iterable
from dataclasses import dataclass

CLASSES = {
    "C": 0, "Db": 1, "D": 2, "Eb": 3, "E": 4, "F": 5,
    "Gb": 6, "G": 7, "Ab": 8, "A": 9, "Bb": 10, "B": 11,
}  # fmt: skip
STEPS = {
    "major": (0, 2, 4, 5, 7, 9, 11),
    "natural minor": (0, 2, 3, 5, 7, 8, 10),
    "harmonic minor": (0, 2, 3, 5, 7, 8, 11),
    "melodic minor": (0, 2, 3, 5, 7, 9, 11),  # ascending
}

# MIAMI: the key the fourth finger plays, left hand / right hand, in the order of STEPS. A melodic
# minor's is the ascending one where the chart gives two. The chart's "II/VII" for C, D, E, G and A
# is spelled out by `_fourths`.
_FOURTHS = {
    "F": "G/Bb G/Bb G/Bb G/Bb",
    "B": "Gb/Bb Gb/A Gb/Bb Gb/Bb",
    "Db": "Gb/Bb Bb/Eb Gb/Eb Gb/Bb",
    "Eb": "Ab/Bb Gb/Bb Gb/Bb Gb/Bb",
    "Gb": "Gb/Bb Gb/Ab Gb/Ab Gb/Eb",
    "Ab": "Db/Bb Gb/Bb Db/Bb Db/Bb",
    "Bb": "Eb/Bb Gb/Bb Gb/Bb G/Bb",
}
# The chart's left-hand C# natural minor names a key that is not in the scale.
MISPRINTS = {("Db", "natural minor", "LH")}

# MANSFIELD: two octaves up, right hand and left hand.
MAJORS = {
    **dict.fromkeys("CGDAE", ("123123412312345", "543213214321321")),
    "Db": ("231234123123412", "321432132143212"),
    "Gb": ("234123123412312", "432132143213212"),
    "B": ("123123412312345", "432143213214321"),
    "F": ("123412312341234", "543213214321321"),
    "Eb": ("312341231234123", "321432132143213"),
    "Ab": ("341231234123123", "321432132143213"),
    "Bb": ("412312341231234", "321432132143213"),
}

# The tonics of each family of arpeggios, then MIAMI's fingers two octaves up for the root position
# and the two inversions, right hand and left hand.
ARPEGGIOS = [
    ("C F G", "D E A", "1231235 5421421 1241245 5421421 1241245 5321321"),
    ("Gb", "Eb", "1231235 5421421 1241245 5421421 1241245 5321321"),
    ("D E A", "", "1231235 5321321 2124124 3213213 1241245 5321321"),
    ("", "C F G", "1231235 5421421 2123123 4214212 1231235 5321321"),
    ("Db Eb Ab", "Db Gb Ab", "3124124 2142142 1241245 5421421 2412412 4214212"),
    ("B", "", "1231235 5321321 2312312 3213213 3123123 2132132"),
    ("", "B", "1231235 5421421 1241245 5421421 2123123 4214212"),
    ("Bb", "", "2124124 3213213 1241245 5421421 1241245 5321321"),
    ("", "Bb", "2312312 3213213 2123123 2132132 1231235 5321321"),
]
# MANSFIELD's root positions where they differ from MIAMI's: (tonic, quality, hand) -> fingers.
# The white-key minors' is its footnote: "Some technique books advocate use of the third finger".
ALSO = {
    **{(tonic, "major", "LH"): "5321321" for tonic in "CFG"},
    **{(tonic, "minor", "LH"): "5321321" for tonic in "CDEFGAB"},
    **{(tonic, "major", "RH"): "4124124" for tonic in ("Db", "Eb", "Ab", "Bb")},
}
TRIADS = {"major": (0, 4, 7), "minor": (0, 3, 7)}


@dataclass(frozen=True)
class Passage:
    name: str
    hand: str  # RH | LH
    pitches: tuple[int, ...]
    accepted: tuple[tuple[str, ...], ...]  # ways to play it: each a string of fingers per note

    def takes(self, fingers: list[int]) -> bool:
        """Whether one of the accepted ways allows these fingers, note for note."""
        return len(fingers) == len(self.pitches) and any(
            all(str(finger) in allowed for finger, allowed in zip(fingers, way, strict=True))
            for way in self.accepted
        )


def _fourths(tonic: str, scale: str) -> dict[str, int]:
    """The pitch class each hand's fourth finger plays."""
    if tonic in _FOURTHS:
        left, right = _FOURTHS[tonic].split()[list(STEPS).index(scale)].split("/")
        return {"LH": CLASSES[left], "RH": CLASSES[right]}
    steps = STEPS[scale]
    return {hand: (CLASSES[tonic] + steps[at]) % 12 for hand, at in (("LH", 1), ("RH", 6))}


def standard(tonic: str, scale: str, hand: str) -> list[int]:
    """The finger of each of the scale's seven degrees, from where the fourth goes: once an
    octave, with 1-2-3 and 1-2-3-4 in turns."""
    keys = [(CLASSES[tonic] + step) % 12 for step in STEPS[scale]]
    fourth = keys.index(_fourths(tonic, scale)[hand])  # ValueError: not in the scale
    from_fourth = [4, 1, 2, 3, 1, 2, 3] if hand == "RH" else [4, 3, 2, 1, 3, 2, 1]
    return [from_fourth[(degree - fourth) % 7] for degree in range(7)]


def _up_and_down(up: list) -> tuple:
    return tuple(up + up[-2::-1])


def _freed(fingers: str, hand: str) -> list[str]:
    """The fingers allowed on each note of two octaves up. The hand is free where no thumb has to
    pass: on the notes outside the first thumb, as 2 or 4 on the B flat that starts a right hand's
    scale, and on an outermost note the pattern would give the thumb."""
    allowed = list(fingers)
    # From the thumb's side: the right hand's low notes, the left hand's high ones.
    inner = range(len(allowed)) if hand == "RH" else range(len(allowed) - 1, -1, -1)
    for at in inner:
        if allowed[at] == "1":
            break
        allowed[at] = "2345"
    if allowed[inner[-1]] == "1":  # nothing comes after it
        allowed[inner[-1]] = "145"
    return allowed


def _scale(tonic: str, scale: str, hand: str) -> Passage:
    base = (60 if hand == "RH" else 48) + CLASSES[tonic]
    up = [base + 12 * octave + step for octave in (0, 1) for step in STEPS[scale]] + [base + 24]
    fingers = standard(tonic, scale, hand)
    allowed = _freed("".join(map(str, [*fingers, *fingers, fingers[0]])), hand)
    return Passage(f"{tonic} {scale}", hand, _up_and_down(up), (_up_and_down(allowed),))


def _keys(tonic: str, quality: str, inversion: int, hand: str) -> list[int]:
    """The seven notes of two octaves up."""
    base = (60 if hand == "RH" else 48) + CLASSES[tonic]
    chord = [base + 12 * octave + step for octave in (0, 1, 2) for step in TRIADS[quality]]
    return chord[inversion : inversion + 7]


def _shape(up: list[int], way: str, hand: str) -> tuple[tuple, list[int]]:
    """What lies under the hand between two thumbs, as it lies for a right hand: each key's
    distance from the first thumb's, in half white keys, and whether it is black among white ones:
    the black keys alone lie as white ones do. And where in the seven
    notes its third finger falls."""
    halves = (0, 1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12)  # half white keys from C, by pitch class
    order = range(7) if hand == "RH" else range(6, -1, -1)
    keys = [up[at] if hand == "RH" else 124 - up[at] for at in order]
    fingers = [way[at] for at in order]
    thumb = fingers.index("1", 0, 4)
    places = [key // 12 * 14 + halves[key % 12] for key in keys]
    black = [key % 12 in (1, 3, 6, 8, 10) for key in keys]
    shape = tuple(
        (places[at] - places[thumb], black[at] and not all(black)) for at in range(thumb, thumb + 4)
    )
    return shape, [order[at] for at in range(7) if (at - thumb) % 3 == 2]


def _chart(inversions: tuple[int, ...]) -> list[tuple[str, str, int, str, list[str]]]:
    """(tonic, quality, inversion, hand, the published ways) of each arpeggio."""
    found = []
    for majors, minors, fingers in ARPEGGIOS:
        ways = fingers.split()
        for quality, tonics in (("major", majors), ("minor", minors)):
            for tonic in tonics.split():
                for inversion in inversions:
                    for offset, hand in enumerate(("RH", "LH")):
                        published = [ways[2 * inversion + offset]]
                        if inversion == 0 and (tonic, quality, hand) in ALSO:
                            published.append(ALSO[tonic, quality, hand])
                        found.append((tonic, quality, inversion, hand, published))
    return found


def _shapes(chart: list) -> dict[tuple, set[str]]:
    """The third fingers, 3 or 4, the sources give each shape."""
    found: dict[tuple, set[str]] = {}
    for tonic, quality, inversion, hand, ways in chart:
        for way in ways:
            shape, thirds = _shape(_keys(tonic, quality, inversion, hand), way, hand)
            found.setdefault(shape, set()).update({way[at] for at in thirds} & {"3", "4"})
    return found


def _arpeggios(inversions: tuple[int, ...]) -> list[Passage]:
    chart = _chart(inversions)
    shapes = _shapes(chart)
    found = []
    for tonic, quality, inversion, hand, ways in chart:
        up = _keys(tonic, quality, inversion, hand)
        accepted = []
        for way in ways:
            shape, thirds = _shape(up, way, hand)
            allowed = _freed(way, hand)
            for at in thirds:
                if allowed[at] in ("3", "4"):
                    allowed[at] = "".join(sorted(shapes[shape]))
            accepted.append(_up_and_down(allowed))
        name = (
            f"{tonic} {quality} arpeggio, " + ("root", "1st inversion", "2nd inversion")[inversion]
        )
        found.append(Passage(name, hand, _up_and_down(up), tuple(accepted)))
    return found


def _scales(kinds: tuple[str, ...]) -> list[Passage]:
    return [
        _scale(tonic, scale, hand)
        for scale in kinds
        for tonic in CLASSES
        for hand in ("RH", "LH")
        if (tonic, scale, hand) not in MISPRINTS
    ]


# HANON: exercises that keep the hand over five keys all bar, the first bar of each going up, as
# white keys above the bar's lowest.
_HANON = {
    1: "02345432", 2: "02543432", 3: "02543234", 4: "01025432", 5: "05453423",
    6: "05453525", 7: "02132432", 8: "02453423", 9: "02324354", 10: "05432323",
    11: "02545434", 13: "20314234", 14: "01323243", 17: "02546545", 18: "01324312",
    19: "05345324",
}  # fmt: skip
# Where the book has the left hand leave a key's finger, for a wide step or to be ready for the
# next bar: (exercise, note of the bar) -> its finger there. Either is accepted.
_HANON_LEFT = {
    (2, 1): "3",
    (3, 1): "3",
    (4, 3): "3",
    (7, 6): "3",
    (7, 7): "4",
    (11, 1): "3",
    (14, 7): "3",
}


def _five_fingers(exercises: Iterable[int]) -> list[Passage]:
    """Four bars going up of each exercise and the note they lead to, for each hand."""
    white = (0, 2, 4, 5, 7, 9, 11)
    found = []
    for exercise in exercises:
        steps = [int(step) for step in _HANON[exercise]]
        # The keys under the five fingers. In 4 the second finger also takes the key beside the
        # thumb's.
        keys = sorted(set(steps) - ({1} if exercise == 4 else set()))
        under = {step: at for at, step in enumerate(keys)} | ({1: 1} if exercise == 4 else {})
        for hand, base in (("RH", 60), ("LH", 48)):
            pitches = [
                base + 12 * ((bar + step) // 7) + white[(bar + step) % 7]
                for bar in range(4)
                for step in steps
            ] + [base + white[4 + steps[0]]]
            way = [
                str(under[step] + 1)
                if hand == "RH"
                else str(5 - under[step]) + _HANON_LEFT.get((exercise, at), "")
                for at, step in enumerate(steps)
            ]
            found.append(
                Passage(f"Hanon {exercise}", hand, tuple(pitches), (tuple(way * 4 + way[:1]),))
            )
    return found


REFERENCE = _scales(("major", "harmonic minor")) + _arpeggios((0,)) + _five_fingers(range(1, 11))
HELD_OUT = (
    _scales(("natural minor", "melodic minor"))
    + _arpeggios((1, 2))
    + _five_fingers((11, 13, 14, 17, 18, 19))
)


# Solid chords, from the lowest key. The triads' three positions are PIANOTE's and GUIDE's, which
# agree; the octave chord is GUIDE's and the seventh chord in root position is PIANOCHORD's.
_SOLID = {"RH": ("135", "125", "135"), "LH": ("531", "531", "521")}
CHORDS = [
    Passage(
        f"{tonic} {quality} triad, " + ("root", "1st inversion", "2nd inversion")[inversion],
        hand,
        tuple(_keys(tonic, quality, inversion, hand)[:3]),
        (tuple(_SOLID[hand][inversion]),),
    )
    for quality in TRIADS
    for tonic in CLASSES
    for inversion in range(3)
    for hand in ("RH", "LH")
] + [
    Passage("C major octave chord", "RH", (60, 64, 67, 72), (tuple("1235"),)),
    Passage("C major octave chord", "LH", (48, 52, 55, 60), (tuple("5421"),)),
    Passage("C seventh chord", "RH", (60, 64, 67, 70), (tuple("1235"),)),
    Passage("C seventh chord", "LH", (48, 52, 55, 58), (tuple("5321"),)),
    Passage("F seventh chord", "RH", (65, 69, 72, 75), (tuple("1235"),)),
    Passage("F seventh chord", "LH", (53, 57, 60, 63), (tuple("5321"),)),
]
