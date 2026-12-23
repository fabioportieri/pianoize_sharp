"""The fingering command. It registers on the same Typer app as the rest of the CLI."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from . import bars, files, fingering, roll
from .arrange_cli import _parse_bars
from .cli import _fail, _read_midi, _refuse_input, app


@app.command("finger")
def finger(
    midi_path: Annotated[Path, typer.Argument(metavar="ARRANGED.mid", exists=True, dir_okay=False)],
    out: Annotated[Path, typer.Option("-o", "--out", help="The JSON file to write.")],
    explain: Annotated[
        str | None,
        typer.Option(
            metavar="A-B",
            help="Print each note of bars A to B with its finger, the next best one and what "
            "each cost was for.",
        ),
    ] = None,
) -> None:
    """Choose a finger for every note of a two-hand arrangement. Only single notes so far: a hand
    that plays two at once is refused."""
    _refuse_input(out, [midi_path], "--out")
    selected = _parse_bars(explain, "--explain")
    midi = _read_midi(midi_path)
    try:
        meter = bars.meter(midi)
        found = fingering.finger(midi, meter)
        files.write(out, lambda path: path.write_text(fingering.dump(found), encoding="utf-8"))
    except (bars.MeterError, fingering.FingeringError, roll.RollError) as exc:
        raise _fail(f"{midi_path}: {exc}") from exc
    except OSError as exc:
        raise _fail(str(exc)) from exc
    if selected is not None:
        first, last = selected
        for note in found:
            if first <= bars.position(meter, note.note.on_tick)[0] <= last:
                typer.echo(fingering.explain(note, meter))
    hands = [note.hand for note in found]
    typer.echo(f"fingers: {hands.count('RH')} right hand, {hands.count('LH')} left hand")
