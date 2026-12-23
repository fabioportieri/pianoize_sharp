"""Published fingerings the fingering search is judged by, as passages with the fingers accepted
for each note.

MIAMI: Prof. Escandon's charts, on a University of Miami page,
https://www.cs.miami.edu/home/burt/music/finger-charts.html: where the fourth finger goes in each
major and minor scale, and the arpeggios with their inversions.
MANSFIELD: the piano handout for new students of Commonwealth University-Mansfield,
https://commonwealthu.edu/documents/music-piano-handout-new-students-mansfield: the major scales
over two octaves, and the root position arpeggios.
Both read on 2026-12-23.

REFERENCE is what the rules may be tuned on. HELD_OUT is only ever looked at to judge them."""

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
ALSO = {
    **{(tonic, "major", "LH"): "5321321" for tonic in "CFG"},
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


def _scale(tonic: str, scale: str, hand: str) -> Passage:
    """Two octaves up and down. The hand is free where no thumb has to pass: on the notes outside
    the first thumb at its little finger's end or its thumb's, as 2 or 4 on the B flat that starts
    a right hand's scale."""
    base = (60 if hand == "RH" else 48) + CLASSES[tonic]
    up = [base + 12 * octave + step for octave in (0, 1) for step in STEPS[scale]] + [base + 24]
    fingers = standard(tonic, scale, hand)
    allowed = [str(finger) for finger in [*fingers, *fingers, fingers[0]]]
    # Outwards from the thumb's side: the right hand's low notes, the left hand's high ones.
    inner = range(15) if hand == "RH" else range(14, -1, -1)
    for at in inner:
        if allowed[at] == "1":
            break
        allowed[at] = "2345"
    if allowed[inner[-1]] == "1":  # the outermost note needs no thumb: nothing comes after it
        allowed[inner[-1]] = "145"
    return Passage(f"{tonic} {scale}", hand, _up_and_down(up), (_up_and_down(allowed),))


def _arpeggio(tonic: str, quality: str, inversion: int, hand: str, ways: list[str]) -> Passage:
    base = (60 if hand == "RH" else 48) + CLASSES[tonic]
    chord = [base + 12 * octave + step for octave in (0, 1, 2) for step in TRIADS[quality]]
    up = chord[inversion : inversion + 7]
    name = f"{tonic} {quality} arpeggio, " + ("root", "1st inversion", "2nd inversion")[inversion]
    return Passage(name, hand, _up_and_down(up), tuple(_up_and_down(list(way)) for way in ways))


def _scales(kinds: tuple[str, ...]) -> list[Passage]:
    return [
        _scale(tonic, scale, hand)
        for scale in kinds
        for tonic in CLASSES
        for hand in ("RH", "LH")
        if (tonic, scale, hand) not in MISPRINTS
    ]


def _arpeggios(inversions: tuple[int, ...]) -> list[Passage]:
    found = []
    for majors, minors, fingers in ARPEGGIOS:
        ways = fingers.split()
        for quality, tonics in (("major", majors), ("minor", minors)):
            for tonic in tonics.split():
                for inversion in inversions:
                    for offset, hand in enumerate(("RH", "LH")):
                        accepted = [ways[2 * inversion + offset]]
                        if inversion == 0 and (tonic, quality, hand) in ALSO:
                            accepted.append(ALSO[tonic, quality, hand])
                        found.append(_arpeggio(tonic, quality, inversion, hand, accepted))
    return found


REFERENCE = _scales(("major", "harmonic minor")) + _arpeggios((0,))
HELD_OUT = _scales(("natural minor", "melodic minor")) + _arpeggios((1, 2))
