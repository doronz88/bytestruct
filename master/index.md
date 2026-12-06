`bytestruct` parses and builds binary wire formats with nothing but the standard library. Fixed-size records are dataclasses whose field annotations name each field's wire type; variable-length data is described by small codecs that compose the way [construct](https://github.com/construct/construct)'s do.

It was extracted from [pymobiledevice3](https://github.com/doronz88/pymobiledevice3), where it replaced construct for every Apple wire protocol the project speaks.

## Why bytestruct

- **Typed.** A [record](https://doronz88.github.io/bytestruct/latest/records/index.md) is a plain dataclass, so `header.size` is an `int` to your type checker and your editor, not a key in a dict. The package is checked by pyright and ships `py.typed`.
- **Fast.** A record's layout is compiled into `struct.Struct` objects once, when the class is defined, so parsing a record is one `unpack_from` per byte-order run. [How it works](https://doronz88.github.io/bytestruct/latest/how-it-works/index.md) has the design and a [benchmark](https://doronz88.github.io/bytestruct/latest/how-it-works/#benchmark) against construct.
- **No dependencies.** Only the standard library (plus `typing_extensions` on Python < 3.11, for `typing.Self`).
- **Python 3.9+.** CI runs the suite on CPython 3.9 through 3.14 (and the 3.15 prerelease) on Linux, macOS and Windows.
- **Composable.** [`Prefixed`, `Switch`, `Aligned`, `PrefixedArray`](https://doronz88.github.io/bytestruct/latest/codecs/index.md) and friends nest like construct's, without `this` expressions, context dictionaries or stream seeking. A codec is a small object with a `read(reader)` and a `build(value)` method.
- **Located errors.** A failure [says where](https://doronz88.github.io/bytestruct/latest/errors/#where-it-went-wrong) the bytes went wrong: the record, the field, the absolute offset and the path through the codecs.
- **Records inside records.** A fixed-size record is a [field of another record](https://doronz88.github.io/bytestruct/latest/records/#nested-records) and an [`Array` element](https://doronz88.github.io/bytestruct/latest/records/#fixed-length-arrays-arrayelement-count), and counts in `SIZE`.
- **Streams.** Records and codecs parse [straight from a file, a socket or an `asyncio` stream](https://doronz88.github.io/bytestruct/latest/streams/index.md), without consuming anything after the value.
- **Extensible.** A [custom field type](https://doronz88.github.io/bytestruct/latest/extending/#custom-fixed-size-field-types) is a `Format` subclass that overrides `decode` and `encode`; a [custom codec](https://doronz88.github.io/bytestruct/latest/extending/#custom-codecs) is a class with a `read` and a `build`.

## A record and its bytes

```
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Annotated

from bytestruct import BinaryStruct, Const, PaddedString, u16, u32


class Kind(IntEnum):
    FILE = 1
    DIRECTORY = 2


@dataclass
class Header(BinaryStruct, byte_order="<"):
    magic: Annotated[u32, Const(0x1F3D5B79)] = field(default=0x1F3D5B79, init=False)
    size: u32
    name: Annotated[str, PaddedString(16)]
    kind: Annotated[Kind, u16]  # parsed into the enum type


header = Header(size=1024, name="notes.txt", kind=Kind.FILE)
data = header.build()
assert len(data) == Header.SIZE == 26
assert data.hex(" ") == (
    "79 5b 3d 1f 00 04 00 00 "  # magic, size
    "6e 6f 74 65 73 2e 74 78 74 00 00 00 00 00 00 00 "  # name, NUL-padded to 16 bytes
    "01 00"  # kind
)

parsed = Header.parse(data)
assert parsed == header
assert parsed.kind is Kind.FILE
```

Bad input raises an error that says where it went wrong:

```
from bytestruct import TruncatedDataError, UnexpectedConstantError

try:
    Header.parse(bytes(26))
except UnexpectedConstantError as e:
    assert str(e) == "Header.magic at offset 0: expected 0x1f3d5b79, got 0x0"

try:
    Header.parse(data[:10])
except TruncatedDataError as e:
    assert (e.record, e.field, e.offset) == ("Header", "name", 8)
```

## Records inside records

A fixed-size record is itself a field type, and an element type for `Array`:

```
from bytestruct import Array, u8


@dataclass
class Point(BinaryStruct, byte_order=">"):
    x: u16
    y: u16


@dataclass
class Polygon(BinaryStruct):
    color: u8
    origin: Annotated[Point, Point]
    corners: Annotated[list[Point], Array(Point, 3)]


polygon = Polygon(7, Point(0, 0), [Point(1, 2), Point(3, 4), Point(5, 6)])
assert Polygon.SIZE == 1 + 4 + 3 * 4
assert Polygon.parse(polygon.build()) == polygon
```

## Variable-length data

Codecs describe what has no fixed size, and compose:

```
from bytestruct import CSTRING, U32_LE, U64_LE, Aligned, Prefixed, Switch

STRING = Aligned(4, Prefixed(U32_LE, CSTRING))  # u32 length, NUL-terminated UTF-8, padded to 4 bytes
OBJECT = Switch(U32_LE, {1: STRING, 2: U64_LE})  # parses to (tag, value)

assert OBJECT.build((1, "hi")) == b"\x01\x00\x00\x00" + b"\x03\x00\x00\x00" + b"hi\x00" + b"\x00"
assert OBJECT.parse(OBJECT.build((1, "hi"))) == (1, "hi")
assert OBJECT.parse(OBJECT.build((2, 7))) == (2, 7)
```

A record field annotated with a codec makes the record variable-length:

```
@dataclass
class Entry(BinaryStruct):
    kind: u8
    name: Annotated[str, CSTRING]


assert Entry(1, "etc").build() == b"\x01etc\x00"
assert Entry.parse(b"\x01etc\x00") == Entry(1, "etc")
```

## Where to go next

- **[Getting started](https://doronz88.github.io/bytestruct/latest/getting-started/index.md)**

  Install it, declare a first record, build and parse it.

- **[Records](https://doronz88.github.io/bytestruct/latest/records/index.md)**

  Every field type: integers, strings, enums, constants, padding, arrays and nested records.

- **[Codecs](https://doronz88.github.io/bytestruct/latest/codecs/index.md)**

  The combinators for variable-length data, and how they compose.

- **[Cookbook](https://doronz88.github.io/bytestruct/latest/cookbook/index.md)**

  Complete formats end to end: a file header, a TLV stream, a message protocol, network packets.

- **[Migrating from construct](https://doronz88.github.io/bytestruct/latest/migrating-from-construct/index.md)**

  A mapping table, side-by-side examples and the behavior differences to watch for.

- **[Type reference](https://doronz88.github.io/bytestruct/latest/reference/index.md)**

  Every public type with a round trip: the bytes it builds and the value it parses back.

- **[API reference](https://doronz88.github.io/bytestruct/latest/api/index.md)**

  Signatures and docstrings, generated from the source.

- **[How it works](https://doronz88.github.io/bytestruct/latest/how-it-works/index.md)**

  What is compiled when a record class is defined, and why parsing is fast.
