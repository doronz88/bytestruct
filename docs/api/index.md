---
search:
  boost: 0.5
---

# API reference

Signatures and docstrings, generated from the source. Every name here is importable from `bytestruct`
(the exceptions also from `bytestruct.exceptions`).

New to the library? Start with [Getting started](../getting-started.md). For each type in use, with the
bytes it builds, see the [Type reference](../reference.md).

| Page | What is on it | Guide |
| --- | --- | --- |
| [Records](records.md) | `BinaryStruct`, `Const`, `Format` and the field types: `u8` … `f64be`, `Bytes`, `PaddedString`, `Array`, `uuid_t`, `ipv4`, `ipv6`, `OpenIntEnum` | [Records](../records.md) |
| [Codecs](codecs.md) | The `Codec` protocol and `CodecBase`, the scalars (`U8` … `F64_BE`), the leaves (`CSTRING`, `GREEDY_BYTES`, …) and the combinators (`Prefixed`, `Aligned`, `PrefixedArray`, `Tuple`, `Switch`) | [Codecs](../codecs.md) |
| [ByteReader](byte-reader.md) | `ByteReader`, the cursor every codec reads from, and `BytesLike` | [ByteReader](../byte-reader.md) |
| [Exceptions](exceptions.md) | `BinaryDataError` and its subclasses | [Errors](../errors.md) |

## The module

::: bytestruct
    options:
      members: false
      show_root_heading: false
      show_root_toc_entry: false
