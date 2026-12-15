import asyncio
import io
import ipaddress
import struct
import sys
import uuid
from dataclasses import dataclass, field
from enum import IntEnum, IntFlag
from typing import Annotated

import pytest

import bytestruct
from bytestruct import (
    CSTRING,
    GREEDY_BYTES,
    GREEDY_STRING,
    PASS,
    U8,
    U16_BE,
    U32_LE,
    Aligned,
    Array,
    BinaryBuildError,
    BinaryDataError,
    BinaryParseError,
    BinaryStruct,
    ByteReader,
    Bytes,
    Const,
    CString,
    Format,
    GreedyString,
    OpenIntEnum,
    PaddedString,
    Prefixed,
    PrefixedArray,
    Switch,
    TruncatedDataError,
    Tuple,
    UnexpectedConstantError,
    i32,
    ipv4,
    ipv6,
    u8,
    u16,
    u32,
    u32be,
    u32le,
    uuid_t,
)

_U32 = struct.Struct("<I")


class Op(IntEnum):
    READ = 1
    WRITE = 2


@dataclass
class Record(BinaryStruct, byte_order=">"):
    magic: Annotated[bytes, Bytes(2), Const(b"RC")] = field(default=b"RC", init=False)
    op: Annotated[Op, u8]
    pid: u32le
    tag: Annotated[bytes, Bytes(3)]
    value: i32
    payload: bytes = b""  # not a wire field


RECORD = Record(Op.WRITE, 0x01020304, b"abc", -2)
RECORD_BYTES = b"RC" + b"\x02" + b"\x04\x03\x02\x01" + b"abc" + b"\xff\xff\xff\xfe"


@dataclass
class Plain(BinaryStruct, byte_order="<"):
    a: u16
    b: u32


def test_build_and_parse_mixed_byte_order() -> None:
    assert Record.SIZE == len(RECORD_BYTES) == 14
    assert RECORD.build() == RECORD_BYTES
    parsed = Record.parse(RECORD_BYTES + b"trailing")
    assert parsed == RECORD
    assert parsed.op is Op.WRITE
    assert parsed.payload == b""


def test_plain_record_round_trip() -> None:
    assert Plain(1, 2).build() == b"\x01\x00\x02\x00\x00\x00"
    assert Plain.parse(b"\x01\x00\x02\x00\x00\x00") == Plain(1, 2)


def test_mixed_byte_order_without_encoders() -> None:
    @dataclass
    class Mixed(BinaryStruct, byte_order="<"):
        a: u16
        b: u32be
        c: u8

    raw = b"\x01\x00" + b"\x00\x00\x00\x02" + b"\x03"
    assert Mixed(1, 2, 3).build() == raw
    assert Mixed.parse(raw) == Mixed(1, 2, 3)
    with pytest.raises(BinaryBuildError):
        Mixed(1, 2, 256).build()


def test_single_field_record() -> None:
    @dataclass
    class Single(BinaryStruct, byte_order="<"):
        value: u16

    assert Single.parse(b"\x01\x02").build() == b"\x01\x02"


def test_parse_with_offset() -> None:
    assert Plain.parse(10*b"\xff" + b"\x01\x00\x02\x00\x00\x00", offset=10) == Plain(1, 2)


def test_truncated_input_raises_truncated_data_error() -> None:
    for cut in range(len(RECORD_BYTES)):
        with pytest.raises(TruncatedDataError):
            Record.parse(RECORD_BYTES[:cut])


def test_constant_is_checked_before_other_conversions() -> None:
    # Wrong magic *and* an invalid enum value: the magic is what gets reported.
    with pytest.raises(UnexpectedConstantError):
        Record.parse(b"XX\x09" + RECORD_BYTES[3:])


def test_short_buffer_with_a_readable_wrong_constant_reports_the_constant() -> None:
    with pytest.raises(UnexpectedConstantError):
        Record.parse(b"XX\x02")
    with pytest.raises(TruncatedDataError):
        Record.parse(b"RC\x02")
    with pytest.raises(TruncatedDataError):
        Record.parse(b"X")  # the constant is not readable yet


def test_errors_report_record_field_and_absolute_offset() -> None:
    with pytest.raises(TruncatedDataError) as truncated:
        Record.parse(RECORD_BYTES[:8])
    assert (truncated.value.record, truncated.value.field, truncated.value.offset) == ("Record", "tag", 7)
    assert str(truncated.value) == "Record.tag at offset 7: expected 3 bytes, found 1"

    # A reader with both a base and an offset: errors report base + offset + field offset.
    reader = ByteReader(b"\0" * 5 + b"XX" + RECORD_BYTES[2:], offset=5, base=100)
    with pytest.raises(UnexpectedConstantError) as wrong_magic:
        Record.read(reader)
    assert (wrong_magic.value.field, wrong_magic.value.offset) == ("magic", 105)
    assert str(wrong_magic.value) == "Record.magic at offset 105: expected b'RC', got b'XX'"

    reader = ByteReader(b"\0" * 5 + b"RC\x09" + RECORD_BYTES[3:], offset=5, base=100)
    with pytest.raises(BinaryParseError) as bad_enum:
        Record.read(reader)
    assert (bad_enum.value.field, bad_enum.value.offset) == ("op", 107)

    with pytest.raises(TruncatedDataError) as short:
        Record.read(ByteReader(b"\0" * 5 + RECORD_BYTES[:10], offset=5, base=100))
    assert (short.value.field, short.value.offset) == ("value", 115)

    nested = ByteReader(b"\0" * 3 + RECORD_BYTES[:4], offset=3).sub(4)
    with pytest.raises(TruncatedDataError) as nested_truncated:
        Record.read(nested)
    assert nested_truncated.value.offset == 3 + 3


def test_constant_at_a_non_zero_field_offset() -> None:
    @dataclass
    class Tail(BinaryStruct):
        a: u8
        magic: Annotated[u16, Const(0x1234)] = field(default=0x1234, init=False)

    assert Tail(7).build() == b"\x07\x34\x12"
    with pytest.raises(UnexpectedConstantError) as wrong:
        Tail.parse(b"\x07\x00\x00")
    assert str(wrong.value) == "Tail.magic at offset 1: expected 0x1234, got 0x0"
    with pytest.raises(UnexpectedConstantError) as wrong_in_reader:
        Tail.read(ByteReader(b"\0\0\x07\x00\x00", offset=2, base=10))
    assert wrong_in_reader.value.offset == 13


def test_build_errors() -> None:
    record = Record(Op.READ, 0, b"abc", 0)
    record.magic = b"XX"
    with pytest.raises(BinaryBuildError) as wrong_magic:
        record.build()
    assert not isinstance(wrong_magic.value, BinaryParseError)
    assert str(wrong_magic.value) == "Record.magic: expected b'RC', got b'XX'"

    with pytest.raises(BinaryBuildError) as out_of_range:
        Record(Op.READ, -1, b"abc", 0).build()
    assert out_of_range.value.record == "Record"
    with pytest.raises(BinaryBuildError):
        Plain(1, 2**32).build()  # the single-pack path

    with pytest.raises(BinaryBuildError) as wrong_length:
        Record(Op.READ, 0, b"ab", 0).build()  # struct would silently pad
    assert (wrong_length.value.record, wrong_length.value.field) == ("Record", "tag")
    with pytest.raises(BinaryBuildError):
        Record(Op.READ, 0, b"abcd", 0).build()  # struct would silently truncate


def test_constant_fields_are_not_encoded_on_build() -> None:
    assert [f.name for f in Record._encoders] == ["tag"]


def test_padded_string() -> None:
    @dataclass
    class Named(BinaryStruct):
        name: Annotated[str, PaddedString(4)]
        lenient: Annotated[str, PaddedString(4, errors="replace")]

    assert Named.parse(b"ab\0x" + b"\xc3\0\0\0") == Named("ab", "�")
    assert Named.parse(b"abc\0" + b"\0\0\0\0").name == "abc"
    assert Named.parse(b"abcd" + b"ab\0\0") == Named("abcd", "ab")  # a full field has no terminator
    with pytest.raises(BinaryParseError, match="invalid UTF-8") as invalid:
        Named.parse(b"\xc3\0\0\0" + b"\0\0\0\0")
    assert invalid.value.field == "name"

    assert Named("ab", "é").build() == b"ab\0\0" + "é".encode() + b"\0\0"
    assert Named("abcd", "éé").build() == b"abcd" + "éé".encode()  # exactly the field size, no terminator
    with pytest.raises(BinaryBuildError, match="does not fit") as too_long:
        Named("abcde", "").build()
    assert too_long.value.field == "name"
    with pytest.raises(BinaryBuildError, match="cannot encode") as unencodable:
        Named("\udcff", "").build()
    assert unencodable.value.field == "name"
    with pytest.raises(BinaryBuildError, match="NUL byte"):
        Named("a\0b", "").build()


def test_uuid_ip_and_array_fields() -> None:
    @dataclass
    class Extras(BinaryStruct, byte_order=">"):
        id: uuid_t
        v4: ipv4
        v6: ipv6
        counts: Annotated[list[int], Array(u16, 3)]
        pinned: Annotated[list[int], Array(u32be, 1)]

    raw = (
        uuid.UUID(int=1).bytes
        + ipaddress.IPv4Address("10.0.0.1").packed
        + ipaddress.IPv6Address("fe80::1").packed
        + b"\x00\x01\x00\x02\x01\x02"  # the record's byte order unless pinned
        + b"\x00\x00\x00\x05"
    )
    assert len(raw) == Extras.SIZE
    assert Extras.parse(raw) == Extras(
        uuid.UUID(int=1), ipaddress.IPv4Address("10.0.0.1"), ipaddress.IPv6Address("fe80::1"), [1, 2, 0x102], [5]
    )
    assert Extras.parse(raw).build() == raw
    with pytest.raises(BinaryBuildError, match="expected 3 elements") as short:
        Extras(uuid.UUID(int=1), ipaddress.IPv4Address("10.0.0.1"), ipaddress.IPv6Address("::1"), [1], [5]).build()
    assert short.value.field == "counts"

    @dataclass
    class V4(BinaryStruct):
        addr: ipv4

    assert V4(ipaddress.IPv4Address("1.2.3.4")).build() == b"\x01\x02\x03\x04"


def test_init_false_fields() -> None:
    @dataclass
    class Padded(BinaryStruct):
        a: u8
        pad: Annotated[bytes, Bytes(2)] = field(default=bytes(2), init=False, compare=False)
        magic: Annotated[u8, Const(7)] = field(default=7, init=False)
        b: u8

    assert Padded(1, 2).build() == b"\x01\x00\x00\x07\x02"
    parsed = Padded.parse(b"\x01\xaa\xbb\x07\x02")
    assert (parsed.a, parsed.pad, parsed.magic, parsed.b) == (1, bytes(2), 7, 2)
    with pytest.raises(UnexpectedConstantError):
        Padded.parse(b"\x01\x00\x00\x08\x02")

    @dataclass
    class OneArgument(BinaryStruct):
        magic: Annotated[u8, Const(7)] = field(default=7, init=False)
        a: u8

    assert OneArgument.parse(b"\x07\x05") == OneArgument(5)

    @dataclass
    class OnlyConstants(BinaryStruct):
        magic: Annotated[u8, Const(7)] = field(default=7, init=False)

    assert OnlyConstants.parse(b"\x07") == OnlyConstants()


def test_records_cannot_be_subclassed() -> None:
    with pytest.raises(TypeError, match="subclassed"):

        @dataclass
        class Derived(Plain):
            c: u8


def test_reader() -> None:
    reader = ByteReader(b"\x01\x02\x03\x04abc\0rest", base=10)
    assert reader.unpack(struct.Struct("<BB")) == (1, 2)
    assert reader.unpack_one(struct.Struct("<H")) == 0x0403
    assert (reader.offset, reader.absolute, reader.remaining) == (4, 14, 8)
    assert reader.read_cstring() == b"abc"
    reader.skip(1)
    assert reader.read_all() == b"est"
    assert reader.remaining == 0


def test_sub_reader_is_a_window_on_the_same_buffer() -> None:
    reader = ByteReader(b"abcdef", offset=2, base=10)
    sub = reader.sub(2)
    assert sub.data is reader.data
    assert (sub.absolute, sub.remaining, reader.offset) == (12, 2, 4)
    with pytest.raises(TruncatedDataError) as truncated:
        sub.read(3)
    assert str(truncated.value) == "at offset 12: expected 3 bytes, found 2"
    for read in (lambda r: r.unpack_one(U32_LE), lambda r: r.skip(3), lambda r: r.sub(3)):
        with pytest.raises(TruncatedDataError):
            read(ByteReader(b"abcdef").sub(2))
    with pytest.raises(TruncatedDataError, match="unterminated"):
        ByteReader(b"ab\0").sub(2).read_cstring()  # the NUL is past the window
    assert sub.read_all() == b"cd"


def test_records_do_not_read_past_the_reader_window() -> None:
    data = bytes(range(1, 8))
    with pytest.raises(TruncatedDataError, match=r"^Plain\.b at offset 2: expected 4 bytes, found 3$"):
        Plain.read(ByteReader(data).sub(5))
    assert Plain.read(ByteReader(data).sub(6)) == Plain(0x0201, 0x06050403)


def test_reader_errors() -> None:
    reader = ByteReader(b"abc", offset=1, base=10)
    with pytest.raises(BinaryParseError, match="invalid size") as negative:
        reader.read(-1)
    assert not isinstance(negative.value, TruncatedDataError)
    assert reader.offset == 1
    for offset in (-1, 4):
        with pytest.raises(BinaryParseError, match="invalid offset"):
            ByteReader(b"abc", offset=offset)
    assert ByteReader(b"abc", offset=3).remaining == 0
    with pytest.raises(TruncatedDataError) as unterminated:
        ByteReader(b"xabc", offset=1, base=10).read_cstring()
    assert unterminated.value.offset == 11


def test_open_int_enum_keeps_unknown_values() -> None:
    class Level(OpenIntEnum):
        INFO = 1

    assert Level(1) is Level.INFO
    unknown = Level(77)
    assert unknown == 77 and isinstance(unknown, Level) and unknown.name == "77"
    assert Level(77) is unknown
    with pytest.raises(ValueError):
        Level("x")


def test_cstring() -> None:
    assert CSTRING.build("hé") == b"h\xc3\xa9\0"
    assert CSTRING.parse(b"h\xc3\xa9\0rest") == "hé"
    with pytest.raises(BinaryBuildError, match="embedded NUL"):
        CSTRING.build("a\0b")
    with pytest.raises(BinaryBuildError):
        CSTRING.build("\udcff")
    with pytest.raises(BinaryParseError, match="invalid UTF-8") as invalid:
        CSTRING.read(ByteReader(b"x\xc3\0", offset=1, base=10))
    assert not isinstance(invalid.value, TruncatedDataError)
    assert invalid.value.offset == 11
    assert CString(errors="replace").parse(b"\xc3\0") == "\ufffd"


def test_scalar_and_bytes_codecs() -> None:
    assert U16_BE.build(0x1234) == b"\x12\x34"
    assert U16_BE.parse(b"\x12\x34") == 0x1234
    with pytest.raises(BinaryBuildError, match="cannot encode 256"):
        U8.build(256)
    assert Bytes(2).read(ByteReader(b"abc")) == b"ab"
    assert Bytes(2).build(bytearray(b"ab")) == b"ab"
    with pytest.raises(BinaryBuildError, match="expected 2 bytes, got 3"):
        Bytes(2).build(b"abc")
    assert PASS.parse(b"abc") is None and PASS.build(None) == b""


def test_prefixed() -> None:
    string = Prefixed(U32_LE, CSTRING)
    assert string.build("ab") == _U32.pack(3) + b"ab\0"
    reader = ByteReader(_U32.pack(3) + b"ab\0" + b"next", base=10)
    assert string.read(reader) == "ab"
    assert (reader.offset, reader.end) == (7, 11)  # the window is restored
    assert reader.read_all() == b"next"
    with pytest.raises(TruncatedDataError, match="at offset 14: expected 5 bytes, found 3"):
        Prefixed(U32_LE, GREEDY_BYTES).read(ByteReader(_U32.pack(5) + b"abc", base=10))
    with pytest.raises(TruncatedDataError, match="unterminated"):
        string.parse(_U32.pack(2) + b"ab\0")  # the terminator is outside the prefixed bytes
    # Bytes the inner value leaves unread are skipped.
    reader = ByteReader(_U32.pack(4) + b"a\0bc" + b"next")
    assert string.read(reader) == "a"
    assert reader.read_all() == b"next"
    with pytest.raises(BinaryBuildError, match="length of 256"):
        Prefixed(U8, GREEDY_BYTES).build(b"x" * 256)


def test_aligned_pads_from_where_the_value_starts() -> None:
    padded = Aligned(4, CSTRING)
    assert padded.build("ab") == b"ab\0\0"
    assert padded.build("abc") == b"abc\0"
    reader = ByteReader(b"xa\0\0\0next", offset=1)
    assert padded.read(reader) == "a"
    assert reader.read_all() == b"next"
    with pytest.raises(TruncatedDataError):
        padded.parse(b"a\0\0")


def test_prefixed_array_and_tuple() -> None:
    assert Tuple(U8, U8, CSTRING).build((1, 2, "a")) == b"\x01\x02a\0"
    assert Tuple(U8, U8, CSTRING).parse(b"\x01\x02a\0") == (1, 2, "a")
    with pytest.raises(BinaryBuildError, match="expected 3 values, got 2"):
        Tuple(U8, U8, CSTRING).build((1, 2))
    entries = PrefixedArray(U8, Tuple(CSTRING, U8))
    data = b"\x02a\0\x01b\0\x02"
    assert entries.build([("a", 1), ("b", 2)]) == data
    assert entries.parse(data) == [("a", 1), ("b", 2)]
    assert entries.parse(b"\x00") == []
    with pytest.raises(TruncatedDataError) as truncated:
        entries.parse(data[:-1])
    assert str(truncated.value) == "[1] at offset 6: expected 1 bytes, found 0"
    with pytest.raises(BinaryBuildError, match=r"^\[1\]: expected 2 values, got 1"):
        entries.build([("a", 1), ("b",)])


class Kind(IntEnum):
    TEXT = 1
    NUMBER = 2


def test_switch() -> None:
    value = Switch(U8, {Kind.TEXT: CSTRING, Kind.NUMBER: U16_BE})
    assert value.build((Kind.TEXT, "a")) == b"\x01a\0"
    assert value.parse(b"\x02\x00\x05") == (2, 5)
    with pytest.raises(BinaryParseError, match="at offset 0: unknown tag 0x3"):
        value.parse(b"\x03")
    with pytest.raises(BinaryBuildError, match="unknown tag 0x3"):
        value.build((3, None))
    with pytest.raises(TruncatedDataError) as truncated:
        value.parse(b"\x02\x00")
    assert str(truncated.value) == "NUMBER at offset 1: expected 2 bytes, found 1"
    with pytest.raises(BinaryBuildError, match=r"^TEXT: embedded NUL"):
        value.build((Kind.TEXT, "a\0"))
    with pytest.raises(BinaryBuildError, match=r"^NUMBER: cannot encode 65536"):
        value.build((Kind.NUMBER, 65536))  # a scalar case
    with pytest.raises(BinaryBuildError, match="cannot encode 256"):
        Switch(U8, {256: PASS}).build((256, None))

    with_default = Switch(U8, {1: U8}, default=PASS)
    assert with_default.parse(b"\x01\x07") == (1, 7)
    assert with_default.parse(b"\x02\x07") == (2, None)
    assert with_default.build((2, None)) == b"\x02"


def test_error_path_through_nested_codecs() -> None:
    tree = PrefixedArray(U8, Switch(U8, {Kind.TEXT: Aligned(4, Prefixed(U32_LE, CSTRING))}))
    data = b"\x02" + b"\x01" + _U32.pack(2) + b"a\0" + b"\0\0" + b"\x01" + _U32.pack(200) + b"x"
    with pytest.raises(TruncatedDataError) as truncated:
        tree.parse(data)
    assert str(truncated.value) == "[1] -> TEXT at offset 15: expected 200 bytes, found 1"
    assert truncated.value.path == ["[1]", "TEXT"]
    located = truncated.value.located(record="R")
    assert (str(located), located.path) == (
        "[1] -> TEXT -> R at offset 15: expected 200 bytes, found 1",
        ["[1]", "TEXT"],
    )


@dataclass
class Named(BinaryStruct, byte_order=">"):
    magic: Annotated[int, u16, Const(0xCAFE)] = field(default=0xCAFE, init=False)
    kind: Annotated[Kind, u8]
    name: Annotated[str, CSTRING]
    body: Annotated[bytes, Prefixed(U16_BE, GREEDY_BYTES)]


def test_record_with_codec_fields() -> None:
    record = Named(Kind.TEXT, "ab", b"xyz")
    data = b"\xca\xfe\x01ab\0\x00\x03xyz"
    assert record.build() == data
    assert Named.parse(data + b"trailing") == record
    assert isinstance(Named.parse(data).kind, Kind)
    assert Named.SIZE == 3  # the fixed-size fields
    reader = ByteReader(data + b"next")
    assert Named.read(reader) == record
    assert reader.read_all() == b"next"
    assert PrefixedArray(U8, Named).parse(b"\x01" + data) == [record]  # records are codecs

    with pytest.raises(UnexpectedConstantError, match=r"Named\.magic at offset 0"):
        Named.parse(b"\x00" * 12)
    with pytest.raises(TruncatedDataError) as truncated:
        Named.parse(data[:-1])
    assert str(truncated.value) == "Named.body at offset 8: expected 3 bytes, found 2"
    with pytest.raises(BinaryBuildError, match=r"^Named\.name: embedded NUL"):
        Named(Kind.TEXT, "a\0", b"").build()


def test_codec_fields_follow_the_fixed_size_fields() -> None:
    with pytest.raises(TypeError, match="must precede the codec fields"):

        @dataclass
        class Interleaved(BinaryStruct):
            name: Annotated[str, CSTRING]
            size: u32


def test_errors_are_value_errors() -> None:
    assert issubclass(TruncatedDataError, BinaryParseError)
    assert issubclass(UnexpectedConstantError, BinaryParseError)
    assert issubclass(BinaryParseError, BinaryDataError)
    assert issubclass(BinaryBuildError, BinaryDataError)
    assert BinaryDataError.__mro__[1:] == (ValueError, *ValueError.__mro__[1:])
    with pytest.raises(ValueError, match="at offset 0"):
        U32_LE.parse(b"")


@pytest.mark.parametrize(
    ("name", "fmt"),
    [
        (f"{kind}{bits}_{order}", f"{'<' if order == 'LE' else '>'}{code}")
        for kind, bits, code in [
            ("U", 16, "H"),
            ("U", 32, "I"),
            ("U", 64, "Q"),
            ("I", 16, "h"),
            ("I", 32, "i"),
            ("I", 64, "q"),
            ("F", 32, "f"),
            ("F", 64, "d"),
        ]
        for order in ("LE", "BE")
    ],
)
def test_every_sized_scalar_exists(name: str, fmt: str) -> None:
    scalar = getattr(bytestruct, name)
    assert name in bytestruct.__all__
    assert scalar.format == fmt
    assert scalar.parse(scalar.build(1)) == 1


def test_greedy_string() -> None:
    assert GREEDY_STRING.build("hé") == b"h\xc3\xa9"
    assert GREEDY_STRING.parse(b"h\xc3\xa9") == "hé"
    pascal = Prefixed(U16_BE, GREEDY_STRING)
    assert pascal.build("ab") == b"\x00\x02ab"
    reader = ByteReader(b"\x00\x02ab" + b"next")
    assert pascal.read(reader) == "ab"
    assert reader.read_all() == b"next"
    with pytest.raises(BinaryParseError, match="invalid UTF-8") as invalid:
        pascal.read(ByteReader(b"x\x00\x01\xff", offset=1, base=10))
    assert invalid.value.offset == 13
    assert GreedyString(errors="replace").parse(b"\xff") == "\ufffd"
    with pytest.raises(BinaryBuildError):
        GREEDY_STRING.build("\udcff")


class Octal(Format):
    """An ASCII-octal number in a fixed-size field (as in cpio headers)."""

    def __init__(self, size: int) -> None:
        super().__init__(f"{size}s")
        self.size = size

    def decode(self, value: bytes) -> int:
        try:
            return int(value, 8)
        except ValueError as e:
            raise BinaryParseError(f"invalid octal number {value!r}") from e

    def encode(self, value: int) -> bytes:
        digits = b"%o" % value
        if len(digits) > self.size:
            raise BinaryBuildError(f"{value:#o} does not fit {self.size} octal digits")
        return digits.rjust(self.size, b"0")


def test_custom_format() -> None:
    @dataclass
    class CpioHeader(BinaryStruct):
        magic: Annotated[bytes, Bytes(6), Const(b"070707")] = field(default=b"070707", init=False)
        mode: Annotated[int, Octal(6)]

    assert CpioHeader(0o100644).build() == b"070707100644"
    assert CpioHeader.parse(b"070707100644") == CpioHeader(0o100644)
    with pytest.raises(BinaryParseError) as invalid:
        CpioHeader.parse(b"070707abcdef")
    assert str(invalid.value) == "CpioHeader.mode at offset 6: invalid octal number b'abcdef'"
    with pytest.raises(BinaryBuildError, match=r"^CpioHeader\.mode: 0o10000000 does not fit"):
        CpioHeader(0o10000000).build()


@pytest.mark.skipif(sys.version_info < (3, 10), reason="dataclass slots need Python 3.10")
def test_slotted_records() -> None:
    @dataclass(slots=True)  # pyright: ignore[reportCallIssue]
    class Slotted(BinaryStruct, byte_order="<"):
        magic: Annotated[u16, Const(9)] = field(default=9, init=False)
        value: u32 = 0

    parsed = Slotted.parse(Slotted(5).build())
    assert type(parsed) is Slotted and parsed == Slotted(5)
    assert parsed.build() == b"\x09\x00\x05\x00\x00\x00"


def test_enum_fields_use_known_members_and_still_reject_unknown_values() -> None:
    class Level(OpenIntEnum):
        INFO = 1

    class Perm(IntFlag):
        R = 1
        W = 2

    @dataclass
    class Entry(BinaryStruct, byte_order="<"):
        op: Annotated[Op, u8]
        level: Annotated[Level, u8]
        perm: Annotated[Perm, u8]

    entry = Entry.parse(b"\x01\x01\x03")
    assert entry.op is Op.READ and entry.level is Level.INFO and entry.perm == Perm.R | Perm.W
    assert Entry.parse(b"\x01\x63\x00").level == 99
    with pytest.raises(BinaryParseError) as e:
        Entry.parse(b"\x09\x01\x00")
    assert (e.value.record, e.value.field, e.value.offset) == ("Entry", "op", 0)


def test_specialized_read_reports_absolute_offsets_and_respects_the_window() -> None:
    @dataclass
    class Tagged(BinaryStruct, byte_order="<"):
        magic: Annotated[u16, Const(0xBEEF)] = field(default=0xBEEF, init=False)
        value: u32 = 0

    data = b"\xaa" * 4 + Tagged(7).build() + b"\xbb"
    reader = ByteReader(data, 4, base=100)
    assert Tagged.read(reader) == Tagged(7)
    assert reader.offset == 4 + Tagged.SIZE
    with pytest.raises(UnexpectedConstantError) as e:
        Tagged.read(ByteReader(b"\x00" * 10, 2, base=50))
    assert (e.value.record, e.value.field, e.value.offset) == ("Tagged", "magic", 52)
    window = ByteReader(data, 4).sub(Tagged.SIZE - 1)
    with pytest.raises(TruncatedDataError) as e:
        Tagged.read(window)
    assert e.value.field == "value"
    assert window.offset == 4  # a failed read does not advance


def test_a_method_the_record_defines_is_not_replaced() -> None:
    @dataclass
    class Custom(BinaryStruct, byte_order="<"):
        value: u16

        def build(self) -> bytes:
            return b"custom"

    assert Custom(1).build() == b"custom"
    assert Custom.parse(b"\x01\x00") == Custom(1)


# Parsing from streams.


@dataclass
class Message(BinaryStruct, byte_order="<"):
    kind: u16
    body: Annotated[bytes, Prefixed(U32_LE, GREEDY_BYTES)]
    name: Annotated[str, Aligned(4, Prefixed(U16_BE, CSTRING))]


MESSAGE = Message(3, b"payload", "hey")


class RecordingStream:
    """A binary stream that records each read size and returns at most ``chunk`` bytes per read."""

    def __init__(self, data: bytes, chunk: int = 1 << 30) -> None:
        self.stream = io.BytesIO(data)
        self.chunk = chunk
        self.sizes: list[int] = []

    def read(self, size: int) -> bytes:
        self.sizes.append(size)
        return self.stream.read(min(size, self.chunk))


@pytest.mark.parametrize("chunk", [1, 3, 1 << 30])
def test_parse_stream_consumes_exactly_the_value(chunk: int) -> None:
    raw = MESSAGE.build()
    stream = RecordingStream(raw + RECORD_BYTES + b"next", chunk)
    assert Message.parse_stream(stream.read) == MESSAGE
    assert stream.stream.tell() == len(raw)
    assert Record.parse_stream(stream.read) == RECORD
    assert stream.stream.read() == b"next"


def test_parse_stream_reads_only_the_missing_bytes() -> None:
    stream = RecordingStream(MESSAGE.build())
    Message.parse_stream(stream.read)
    # The minimum (the fixed part and both lengths), the rest of the body, the name's length, the name, padding.
    assert stream.sizes == [Message.SIZE + 4 + 2, len(b"payload") - 2, 2, len(b"hey\0"), 2]


def test_parse_stream_codecs() -> None:
    raw = Switch(U8, {1: Prefixed(U8, GREEDY_BYTES)}).build((1, b"ab")) + U32_LE.build(7) + b"tail"
    stream = io.BytesIO(raw)
    assert Switch(U8, {1: Prefixed(U8, GREEDY_BYTES)}).parse_stream(stream.read) == (1, b"ab")
    assert U32_LE.parse_stream(stream.read) == 7
    assert stream.read() == b"tail"


@pytest.mark.parametrize(
    ("codec", "raw", "value", "sizes"),
    [
        # The minimum is 3 bytes: the u8, the length and a terminator.
        (Tuple(U8, Prefixed(U8, GREEDY_BYTES), CSTRING), b"\x07\x02abc\0", (7, b"ab", "c"), [3, 1, 1, 1]),
        (PrefixedArray(U8, U16_BE), b"\x02\x00\x01\x00\x02", [1, 2], [1, 2, 2]),
        (Aligned(4, Prefixed(U8, GREEDY_BYTES)), b"\x02ab\0", b"ab", [1, 2, 1]),
        (Tuple(Bytes(3)), b"abc", (b"abc",), [3]),
    ],
)
def test_parse_stream_starts_with_the_minimum_size(codec, raw: bytes, value, sizes: list[int]) -> None:
    stream = RecordingStream(raw + b"next")
    assert codec.parse_stream(stream.read) == value
    assert stream.sizes == sizes
    assert stream.stream.read() == b"next"


def test_parse_stream_cstring_reads_a_byte_at_a_time() -> None:
    stream = RecordingStream(b"abc\0rest")
    assert CSTRING.parse_stream(stream.read) == "abc"
    assert stream.sizes == [1, 1, 1, 1]
    assert stream.stream.read() == b"rest"


def test_parse_stream_greedy_value_needs_a_prefix() -> None:
    with pytest.raises(BinaryParseError, match="greedy") as e:
        GREEDY_BYTES.parse_stream(io.BytesIO(b"data").read)
    assert not isinstance(e.value, TruncatedDataError)


def test_parse_stream_ended() -> None:
    raw = MESSAGE.build()
    with pytest.raises(TruncatedDataError) as e:
        Message.parse_stream(io.BytesIO(raw[:-3]).read)
    assert e.value.offset == len(raw) - 3


def test_parse_stream_malformed_value_reads_no_further() -> None:
    # The name's prefix says 3 bytes, but they hold no terminator: more data cannot fix that.
    raw = Message(3, b"", "x").build()[: Message.SIZE + 4] + b"\x00\x03abc" + b"more"
    stream = io.BytesIO(raw)
    with pytest.raises(TruncatedDataError) as e:
        Message.parse_stream(stream.read)
    assert e.value.needed is None
    assert stream.tell() == len(raw) - len(b"more")


def test_parse_stream_wrong_constant_fails_before_reading_on() -> None:
    stream = io.BytesIO(b"XX" + RECORD_BYTES[2:] + b"more")
    with pytest.raises(UnexpectedConstantError):
        Record.parse_stream(stream.read)
    assert stream.tell() == Record.SIZE


def test_truncated_data_error_located_keeps_needed() -> None:
    error = TruncatedDataError("short")
    error.needed = 5
    error = error.located(record="R", field="f", offset=1)
    assert (error.needed, error.record, error.field, error.offset) == (5, "R", "f", 1)
    assert TruncatedDataError("short").needed is None


def test_parse_stream_async() -> None:
    async def scenario() -> None:
        reader = asyncio.StreamReader()
        reader.feed_data(MESSAGE.build() + RECORD_BYTES[:5])
        reader.feed_eof()
        assert await Message.parse_stream_async(reader.readexactly) == MESSAGE
        with pytest.raises(asyncio.IncompleteReadError):
            await Record.parse_stream_async(reader.readexactly)

    asyncio.run(scenario())


def test_parse_stream_async_waits_for_data() -> None:
    async def scenario() -> None:
        reader = asyncio.StreamReader()
        raw = MESSAGE.build()
        task = asyncio.ensure_future(Message.parse_stream_async(reader.readexactly))
        for i in range(len(raw)):
            reader.feed_data(raw[i : i + 1])
            await asyncio.sleep(0)
        reader.feed_data(b"next")
        assert await task == MESSAGE
        assert await reader.readexactly(4) == b"next"

    asyncio.run(scenario())


@dataclass
class Point(BinaryStruct, byte_order=">"):
    magic: Annotated[u8, Const(0x50)] = field(default=0x50, init=False)
    x: u16
    y: u16


@dataclass
class Segment(BinaryStruct):
    kind: u8
    start: Annotated[Point, Point]
    end: Annotated[Point, Point]
    length: u32


SEGMENT = Segment(7, Point(1, 2), Point(3, 4), 0x100)
SEGMENT_BYTES = b"\x07" + b"\x50\x00\x01\x00\x02" + b"\x50\x00\x03\x00\x04" + b"\x00\x01\x00\x00"


def test_nested_fixed_size_record_is_a_fixed_size_field() -> None:
    assert Segment.SIZE == 1 + 5 + 5 + 4  # the nested records count, and a fixed-size field follows them
    assert SEGMENT.build() == SEGMENT_BYTES
    assert Segment.parse(SEGMENT_BYTES) == SEGMENT
    assert Segment.parse(SEGMENT_BYTES + b"trailing") == SEGMENT
    assert Segment.parse(memoryview(SEGMENT_BYTES)) == SEGMENT
    # the nested record keeps its own byte order
    assert Segment.parse(SEGMENT_BYTES).end.y == 4
    reader = ByteReader(b"\0" * 2 + SEGMENT_BYTES, offset=2)
    assert Segment.read(reader) == SEGMENT
    assert reader.remaining == 0
    assert PrefixedArray(U8, Segment).parse(b"\x02" + SEGMENT_BYTES * 2) == [SEGMENT, SEGMENT]
    assert Segment.parse_stream(io.BytesIO(SEGMENT_BYTES + b"next").read) == SEGMENT


def test_nested_record_errors_are_located_in_the_outer_buffer() -> None:
    corrupted = bytearray(SEGMENT_BYTES)
    corrupted[6] = 0x51  # the second point's magic
    with pytest.raises(UnexpectedConstantError) as wrong_magic:
        Segment.parse(bytes(corrupted))
    assert str(wrong_magic.value) == "Segment.end -> Point.magic at offset 6: expected 0x50, got 0x51"
    assert wrong_magic.value.offset == 6

    with pytest.raises(UnexpectedConstantError) as in_reader:
        Segment.read(ByteReader(b"\0" * 10 + bytes(corrupted), offset=10))
    assert in_reader.value.offset == 16

    with pytest.raises(TruncatedDataError) as truncated:
        Segment.parse(SEGMENT_BYTES[:8])
    assert str(truncated.value) == "Segment.end at offset 6: expected 5 bytes, found 2"

    with pytest.raises(BinaryBuildError) as unbuildable:
        Segment(7, Point(1, 2), Point(3, 0x10000), 0).build()
    assert unbuildable.value.path == ["Segment.end"]
    assert unbuildable.value.record == "Point"


def test_nested_record_with_codec_fields_stays_a_codec_field() -> None:
    @dataclass
    class Named(BinaryStruct):
        size: u8
        name: Annotated[str, CSTRING]

    @dataclass
    class Holder(BinaryStruct):
        tag: u8
        named: Annotated[Named, Named]

    assert Holder.SIZE == 1
    assert Holder.parse(b"\x01\x02ab\x00") == Holder(1, Named(2, "ab"))

    with pytest.raises(TypeError, match="fixed-size fields must precede the codec fields"):

        @dataclass
        class Interleaved(BinaryStruct):
            named: Annotated[Named, Named]
            tag: u8

    with pytest.raises(TypeError, match="Named has no fixed size"):
        Array(Named, 2)


def test_bare_record_annotation_is_still_a_non_wire_field() -> None:
    @dataclass
    class Cached(BinaryStruct):
        size: u8
        point: Point = field(default_factory=lambda: Point(0, 0))

    assert Cached.SIZE == 1
    assert Cached.parse(b"\x05") == Cached(5)


@dataclass
class Path(BinaryStruct):
    count: u8
    points: Annotated[list[Point], Array(Point, 2)]
    closed: u8


PATH = Path(2, [Point(1, 2), Point(3, 4)], 1)
PATH_BYTES = b"\x02" + b"\x50\x00\x01\x00\x02" + b"\x50\x00\x03\x00\x04" + b"\x01"


def test_array_of_records_field() -> None:
    assert Path.SIZE == 1 + 2 * 5 + 1
    assert PATH.build() == PATH_BYTES
    assert Path.parse(PATH_BYTES) == PATH

    corrupted = bytearray(PATH_BYTES)
    corrupted[6] = 0
    with pytest.raises(UnexpectedConstantError) as wrong_magic:
        Path.parse(bytes(corrupted))
    assert str(wrong_magic.value) == "Path.points -> [1] -> Point.magic at offset 6: expected 0x50, got 0x0"

    with pytest.raises(BinaryBuildError, match="expected 2 elements, got 1") as wrong_count:
        Path(2, [Point(1, 2)], 1).build()
    assert (wrong_count.value.record, wrong_count.value.field) == ("Path", "points")

    with pytest.raises(BinaryBuildError) as unbuildable:
        Path(2, [Point(1, 2), Point(-1, 4)], 1).build()
    assert unbuildable.value.path == ["Path.points", "[1]"]


def test_array_is_a_codec() -> None:
    points = Array(Point, 2)
    data = PATH_BYTES[1:-1]
    assert points.parse(data) == PATH.points
    assert points.build(PATH.points) == data
    assert points.parse_stream(io.BytesIO(data + b"next").read) == PATH.points
    assert Array(u16, 3).parse(b"\x01\x00\x02\x00\x03\x00") == [1, 2, 3]
    assert Array(u16, 3, ">").build([1, 2, 3]) == b"\x00\x01\x00\x02\x00\x03"
    assert PrefixedArray(U8, Array(u32be, 1)).parse(b"\x02\x00\x00\x00\x01\x00\x00\x00\x02") == [[1], [2]]

    reader = ByteReader(b"\0" * 4 + data, offset=4)
    assert points.read(reader) == PATH.points
    assert reader.remaining == 0

    with pytest.raises(TruncatedDataError):
        points.parse(data[:-1])
    corrupted = b"\0" * 4 + data[:5] + b"\x00" + data[6:]
    with pytest.raises(UnexpectedConstantError) as wrong_magic:
        points.read(ByteReader(corrupted, offset=4))
    assert str(wrong_magic.value) == "[1] -> Point.magic at offset 9: expected 0x50, got 0x0"

    # an array is a fixed-size field, so it cannot follow a codec field
    with pytest.raises(TypeError, match="fixed-size fields must precede the codec fields"):

        @dataclass
        class Trailing(BinaryStruct):
            name: Annotated[str, CSTRING]
            points: Annotated[list[Point], Array(Point, 2)]
