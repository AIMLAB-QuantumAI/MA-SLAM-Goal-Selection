"""Byte-format parity with ``sim2d.comm``, checked at import instead of assumed.

The emulator must fragment and count bytes exactly as ``CommTransport`` does, or the comparison report
compares two different quantities. ``sim2d.comm`` keeps those two structs private (``_MESSAGE_HEADER``,
``_FRAGMENT_HEADER``), so this module restates them and then verifies the restatement against the
originals. If ``sim2d/comm.py`` ever changes its envelope, importing the emulator fails loudly here
rather than silently producing a report whose two columns no longer mean the same thing.
"""
from __future__ import annotations

import struct

from .. import comm as _comm

#: ``!4sBIIIQdHHHHI`` -- magic, kind, origin, sender, receiver, seq, created_tick, payload_version,
#: ttl, fragment_index, fragment_count, payload_size. Mirrors ``sim2d.comm._MESSAGE_HEADER``.
MESSAGE_HEADER = struct.Struct("!4sBIIIQdHHHHI")
#: ``!4sII`` -- magic, fragment index, fragment count. Mirrors ``sim2d.comm._FRAGMENT_HEADER``.
FRAGMENT_HEADER = struct.Struct("!4sII")

MESSAGE_MAGIC = b"COM1"
FRAGMENT_MAGIC = b"FRG1"


class FrameFormatDrift(RuntimeError):
    """``sim2d.comm`` changed its wire envelope; the emulator's byte accounting is no longer comparable."""


def assert_frame_format_matches_comm() -> None:
    """Raise :class:`FrameFormatDrift` unless this module still mirrors ``sim2d.comm``'s structs."""
    for name, mine in (("_MESSAGE_HEADER", MESSAGE_HEADER), ("_FRAGMENT_HEADER", FRAGMENT_HEADER)):
        theirs = getattr(_comm, name, None)
        if theirs is None:
            raise FrameFormatDrift(f"sim2d.comm no longer defines {name}; update sim2d/network_emulation/"
                                   "comm_formats.py before trusting any byte comparison")
        if theirs.format != mine.format or theirs.size != mine.size:
            raise FrameFormatDrift(
                f"sim2d.comm.{name} is {theirs.format!r} ({theirs.size} B) but the emulator mirrors "
                f"{mine.format!r} ({mine.size} B); the two engines would count different byte layers")


assert_frame_format_matches_comm()
