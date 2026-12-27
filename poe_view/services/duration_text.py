"""Eine Dauer als Text, für Lab, Delve und Atlas gemeinsam."""

from __future__ import annotations


def format_duration(sekunden: float) -> str:
    """"4:42" bzw. "1:02:05" — wie eine Stoppuhr."""
    gesamt = int(round(sekunden))
    stunden, rest = divmod(gesamt, 3600)
    minuten, sek = divmod(rest, 60)
    return f"{stunden}:{minuten:02d}:{sek:02d}" if stunden else f"{minuten}:{sek:02d}"
