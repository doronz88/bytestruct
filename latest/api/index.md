# API reference

Signatures and docstrings, generated from the source. Every name here is importable from `bytestruct` (the exceptions also from `bytestruct.exceptions`).

New to the library? Start with [Getting started](https://doronz88.github.io/bytestruct/latest/getting-started/index.md). For each type in use, with the bytes it builds, see the [Type reference](https://doronz88.github.io/bytestruct/latest/reference/index.md).

| Page                                                                                | What is on it                                                                                                                                                                                  | Guide                                                                           |
| ----------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------- |
| [Records](https://doronz88.github.io/bytestruct/latest/api/records/index.md)        | `BinaryStruct`, `Const`, `Format` and the field types: `u8` … `f64be`, `Bytes`, `PaddedString`, `Array`, `uuid_t`, `ipv4`, `ipv6`, `OpenIntEnum`                                               | [Records](https://doronz88.github.io/bytestruct/latest/records/index.md)        |
| [Codecs](https://doronz88.github.io/bytestruct/latest/api/codecs/index.md)          | The `Codec` protocol and `CodecBase`, the scalars (`U8` … `F64_BE`), the leaves (`CSTRING`, `GREEDY_BYTES`, …) and the combinators (`Prefixed`, `Aligned`, `PrefixedArray`, `Tuple`, `Switch`) | [Codecs](https://doronz88.github.io/bytestruct/latest/codecs/index.md)          |
| [ByteReader](https://doronz88.github.io/bytestruct/latest/api/byte-reader/index.md) | `ByteReader`, the cursor every codec reads from, and `BytesLike`                                                                                                                               | [ByteReader](https://doronz88.github.io/bytestruct/latest/byte-reader/index.md) |
| [Exceptions](https://doronz88.github.io/bytestruct/latest/api/exceptions/index.md)  | `BinaryDataError` and its subclasses                                                                                                                                                           | [Errors](https://doronz88.github.io/bytestruct/latest/errors/index.md)          |

## The module

Declarative binary records and composable codecs, on the standard library alone.

Fixed-size records are declared as dataclasses deriving from BinaryStruct, with each field's wire type given by its annotation:

```
@dataclass
class Header(BinaryStruct, byte_order="<"):
    magic: Annotated[u32, Const(0x1F3D5B79)] = field(default=0x1F3D5B79, init=False)
    size: u32
    name: Annotated[str, PaddedString(16)]
    kind: Annotated[SomeIntEnum, u16]  # parsed into the enum type

header = Header.parse(data)  # short input -> TruncatedDataError, wrong magic -> UnexpectedConstantError
data = header.build()  # an unencodable value or a wrong constant -> BinaryBuildError
```

The layout is compiled into `struct.Struct` objects once, when the class is defined, so a parse is one `unpack_from` per byte-order run. Wire fields are positional `__init__` parameters in wire order; a field declared `= field(default=..., init=False)` is left out of `__init__`: parse skips its bytes (padding) and build packs its default (on a `Const` field, the constant). Fields without a wire type may follow the wire fields and are ignored by parse/build. Records cannot be subclassed.

Variable-length values are described by codecs, which compose like construct's:

```
STRING = Aligned(4, Prefixed(U32_LE, CSTRING))  # u32 length, NUL-terminated UTF-8, padded to 4 bytes
OBJECT = Switch(U32_LE, {1: STRING, 2: U64_LE})  # parses to (tag, value)
```

A codec is anything with `read(reader)` and `build(value)`: the Codec combinators, the scalars (`U32_LE`, ...), `Bytes(n)`, and record classes themselves. A record field annotated with a codec (`name: Annotated[str, CSTRING]`) makes the record variable-length; such fields follow the fixed-size ones. Formats with no declarative shape are read by hand with ByteReader.
