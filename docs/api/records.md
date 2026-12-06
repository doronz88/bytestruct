# Records

The record base class, the markers that go in a field's `Annotated[...]`, and the field types. The
[Records guide](../records.md) explains them with examples; [Extending bytestruct](../extending.md) covers
writing a `Format` of your own.

The module docstring that `BinaryStruct`'s refers to is on the [overview page](index.md#the-module).

## The record

::: bytestruct.BinaryStruct

::: bytestruct.Const

## Field formats

::: bytestruct.Format

::: bytestruct.Bytes

::: bytestruct.PaddedString

::: bytestruct.Array

::: bytestruct.OpenIntEnum

## Integer fields

In the record's byte order:

::: bytestruct.u8

::: bytestruct.u16

::: bytestruct.u32

::: bytestruct.u64

::: bytestruct.i8

::: bytestruct.i16

::: bytestruct.i32

::: bytestruct.i64

With a pinned byte order:

::: bytestruct.u16le

::: bytestruct.u16be

::: bytestruct.u32le

::: bytestruct.u32be

::: bytestruct.u64le

::: bytestruct.u64be

::: bytestruct.i16le

::: bytestruct.i16be

::: bytestruct.i32le

::: bytestruct.i32be

::: bytestruct.i64le

::: bytestruct.i64be

## Float fields

::: bytestruct.f32

::: bytestruct.f64

::: bytestruct.f32le

::: bytestruct.f32be

::: bytestruct.f64le

::: bytestruct.f64be

## UUID and IP address fields

::: bytestruct.uuid_t

::: bytestruct.ipv4

::: bytestruct.ipv6
