# Codecs

Codecs describe variable-length data: each has a `read(reader)` and a `build(value)`. The
[Codecs guide](../codecs.md) explains them with examples, [Streams](../streams.md) covers `parse_stream`,
and [Extending bytestruct](../extending.md) covers writing your own.

## The protocol

::: bytestruct.Codec

::: bytestruct.CodecBase

## Scalars

::: bytestruct.Scalar

::: bytestruct.U8

::: bytestruct.U16_LE

::: bytestruct.U16_BE

::: bytestruct.U32_LE

::: bytestruct.U32_BE

::: bytestruct.U64_LE

::: bytestruct.U64_BE

::: bytestruct.I16_LE

::: bytestruct.I16_BE

::: bytestruct.I32_LE

::: bytestruct.I32_BE

::: bytestruct.I64_LE

::: bytestruct.I64_BE

::: bytestruct.F32_LE

::: bytestruct.F32_BE

::: bytestruct.F64_LE

::: bytestruct.F64_BE

## Leaves

::: bytestruct.CString

::: bytestruct.CSTRING

::: bytestruct.GreedyBytes

::: bytestruct.GREEDY_BYTES

::: bytestruct.GreedyString

::: bytestruct.GREEDY_STRING

::: bytestruct.Pass

::: bytestruct.PASS

## Combinators

::: bytestruct.Prefixed

::: bytestruct.Aligned

::: bytestruct.PrefixedArray

::: bytestruct.Tuple

::: bytestruct.Switch
