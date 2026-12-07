"""Lossless little-endian WDBC reader. No third-party dependencies."""
from __future__ import annotations

import struct
from pathlib import Path


class DBCError(ValueError):
    pass


class DBC:
    def __init__(self, data: bytes):
        if len(data) < 20:
            raise DBCError("Truncated WDBC header")
        magic, count, self.fields, self.width, size = struct.unpack_from("<4s4I", data)
        if magic != b"WDBC" or not self.fields or not self.width:
            raise DBCError("Not a supported WDBC file")
        end = 20 + count * self.width
        if len(data) != end + size or not size:
            raise DBCError("WDBC size does not match its header")
        self.records = [data[i:i + self.width] for i in range(20, end, self.width)]
        self.strings = bytearray(data[end:])
        if self.strings[0] != 0 or self.strings[-1] != 0:
            raise DBCError("Invalid WDBC string block")

    @classmethod
    def read(cls, path: Path) -> DBC:
        return cls(path.read_bytes())

    def require(self, fields: int, width: int | None = None):
        if self.fields != fields or self.width != (width if width is not None else fields * 4):
            raise DBCError(f"Unexpected schema: {self.fields} fields, {self.width} bytes")

    def words(self, record: bytes) -> list[int]:
        if self.width % 4:
            raise DBCError("Packed-byte table is not an array of uint32")
        return list(struct.unpack(f"<{self.width // 4}I", record))

    def pack(self, values: list[int]) -> bytes:
        result = struct.pack(f"<{len(values)}I", *values)
        if len(result) != self.width:
            raise DBCError("Record width mismatch")
        return result

    def by_id(self, entry: int) -> list[int]:
        found = [r for r in self.records if struct.unpack_from("<I", r)[0] == entry]
        if len(found) != 1:
            raise DBCError(f"Expected exactly one record ID {entry}, found {len(found)}")
        return self.words(found[0])

    def append(self, values: list[int]):
        if any(struct.unpack_from("<I", r)[0] == values[0] for r in self.records):
            raise DBCError(f"Refusing to overwrite existing ID {values[0]}")
        self.records.append(self.pack(values))

    def next_id(self) -> int:
        return max(struct.unpack_from("<I", r)[0] for r in self.records) + 1

    def string(self, value: str) -> int:
        encoded = value.encode("utf-8") + b"\0"
        if b"\0" in encoded[:-1]:
            raise DBCError("Embedded NUL in string")
        offset = len(self.strings)
        self.strings.extend(encoded)
        return offset

    def localized(self, row: list[int], start: int, en: str, ru: str):
        row[start:start + 16] = [0] * 16
        row[start] = self.string(en)
        row[start + 8] = self.string(ru)

    def bytes(self) -> bytes:
        return (struct.pack("<4s4I", b"WDBC", len(self.records), self.fields,
                            self.width, len(self.strings))
                + b"".join(self.records) + bytes(self.strings))
