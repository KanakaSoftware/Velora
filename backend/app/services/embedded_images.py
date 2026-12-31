"""The pictures found inside an uploaded Word or Excel file."""

from dataclasses import dataclass


@dataclass(frozen=True)
class EmbeddedImages:
    readable: tuple[tuple[bytes, str], ...] = ()  # (bytes, mime_type) of each picture within the size limit
    has_oversized: bool = False
