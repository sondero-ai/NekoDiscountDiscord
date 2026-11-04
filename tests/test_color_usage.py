"""Guard against passing RGB tuples straight to ``discord.Embed``.

``src.constants.colors.EmbedColors`` stores colours as ``(r, g, b)`` tuples.
``discord.Embed(color=...)`` accepts only ``discord.Colour``, ``int`` or None,
so a raw tuple raises ``TypeError: Expected discord.Colour, int, or None...
received tuple instead`` at runtime — inside an error handler that failure is
silent. Always wrap: ``discord.Color.from_rgb(*EmbedColors.SUCCESS)``.
"""

import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
RAW_TUPLE_COLOR = re.compile(r"color\s*=\s*EmbedColors\.[A-Z_]+")


def test_no_raw_rgb_tuple_passed_as_embed_color() -> None:
    offenders = []
    for path in SRC.rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if RAW_TUPLE_COLOR.search(line):
                offenders.append(f"{path.relative_to(SRC.parent)}:{lineno}: {line.strip()}")
    assert not offenders, "Embed colour passed as an RGB tuple:\n" + "\n".join(offenders)
