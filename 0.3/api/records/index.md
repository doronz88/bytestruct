# Records

The record base class, the markers that go in a field's `Annotated[...]`, and the field types. The [Records guide](https://doronz88.github.io/bytestruct/latest/records/index.md) explains them with examples; [Extending bytestruct](https://doronz88.github.io/bytestruct/latest/extending/index.md) covers writing a `Format` of your own.

The module docstring that `BinaryStruct`'s refers to is on the [overview page](https://doronz88.github.io/bytestruct/latest/api/#the-module).

## The record

### bytestruct.BinaryStruct

Base for dataclasses describing a binary record; see the module docstring.

Record classes are codecs themselves (`read`/`build`), so they nest inside other records and combinators.

Source code in `bytestruct/__init__.py`

```
class BinaryStruct:
    """Base for dataclasses describing a binary record; see the module docstring.

    Record classes are codecs themselves (``read``/``build``), so they nest inside other records and combinators.
    """

    # Computed once per record class by ``__init_subclass__``.
    SIZE: ClassVar[int]  # of the fixed-size fields (all of a record without codec fields)
    _fields: ClassVar[tuple[_Field, ...]]  # in wire order
    _codec_fields: ClassVar[tuple[_CodecField, ...]]
    _runs: ClassVar[tuple[_Run, ...]]
    _consts: ClassVar[tuple[_Field, ...]]
    _const_getter: ClassVar[Callable[[Any], Any]]  # instance -> its constant fields' values
    _const_values: ClassVar[Any]  # what ``_const_getter`` must return
    _decoders: ClassVar[tuple[_Field, ...]]
    _encoders: ClassVar[tuple[_Field, ...]]  # non-constant fields whose format converts values before packing
    _getter: ClassVar[Callable[[Any], tuple[Any, ...]]]  # instance -> its fixed-size field values
    _init_indices: ClassVar[Optional[list[int]]]  # the fixed-size fields passed to ``__init__``, if not all of them

    def __init_subclass__(cls, byte_order: str = "<", **kwargs: Any) -> None:
        """Compile the record: runs once per class, when the ``class`` statement executes (before ``@dataclass``).

        It lays out the fields, groups them into one ``struct.Struct`` per byte-order run, precomputes the
        constant, decoder and encoder lists, and gives the record dedicated ``parse``/``read``/``build`` when its
        shape allows (:func:`_specialize`). See docs/how-it-works.md for the walkthrough.
        """
        super().__init_subclass__(**kwargs)
        if cls.__bases__ != (BinaryStruct,):
            raise TypeError(f"{cls.__name__}: records cannot be subclassed or mixed with other bases")
        fields, codec_fields = _layout(cls, byte_order)
        cls._fields = tuple(fields)
        cls._codec_fields = tuple(codec_fields)
        cls._runs = tuple(_runs(fields))
        cls._consts = tuple(f for f in fields if f.const is not _NO_CONST)
        cls._decoders = tuple(f for f in fields if _overrides(f.fmt, "decode"))
        # A constant was checked before packing, so it never needs encoding.
        cls._encoders = tuple(f for f in fields if _overrides(f.fmt, "encode") and f.const is _NO_CONST)
        cls.SIZE = sum(f.struct.size for f in fields)
        cls._getter = _tuple_getter([f.name for f in fields])  # pyright: ignore[reportAttributeAccessIssue]
        cls._init_indices = None if all(f.init for f in fields) else [f.index for f in fields if f.init]
        if cls._consts:
            # ``attrgetter`` returns the bare value for one name and a tuple for several; compare likewise.
            cls._const_getter = operator.attrgetter(*(f.name for f in cls._consts))
            consts = [f.const for f in cls._consts]
            cls._const_values = consts[0] if len(consts) == 1 else tuple(consts)
        _specialize(cls)

    @classmethod
    def parse(cls, data: BytesLike) -> Self:
        """Parse the record from the start of ``data``; trailing bytes are ignored."""
        if cls._codec_fields:
            return cls.read(ByteReader(data))
        return cls._parse(data, 0, len(data), 0)

    @classmethod
    def parse_stream(cls, read: Callable[[int], BytesLike]) -> Self:
        """Parse the record from a stream and leave the stream right after it, like :meth:`CodecBase.parse_stream`."""
        return _parse_stream(cls, read)

    @classmethod
    async def parse_stream_async(cls, read: Callable[[int], Awaitable[BytesLike]]) -> Self:
        """:meth:`parse_stream` for an asynchronous ``read``, like :meth:`CodecBase.parse_stream_async`."""
        return await _parse_stream_async(cls, read)

    @classmethod
    def read(cls, reader: ByteReader) -> Self:
        """Parse the record at the reader's offset and advance past it."""
        start = reader.offset
        if not cls._codec_fields:
            record = cls._parse(reader.data, start, reader.end, reader.base)
            reader.offset = start + cls.SIZE
            return record
        values = cls._unpack(reader.data, start, reader.end, reader.base)
        reader.offset = start + cls.SIZE
        for field in cls._codec_fields:
            try:
                values.append(field.codec.read(reader))
            except BinaryDataError as e:
                e.within(f"{cls.__name__}.{field.name}")
                raise
        return cls(*values)

    @classmethod
    def _parse(cls, data: BytesLike, start: int, end: int, base: int) -> Self:
        """Parse at ``data[start:end]``; ``base + start`` is that position's absolute offset (for errors)."""
        return cls(*cls._unpack(data, start, end, base))

    @classmethod
    def _unpack(cls, data: BytesLike, start: int, end: int, base: int) -> list[Any]:
        """The ``__init__`` arguments of the fixed-size fields at ``data[start:end]``."""
        if end - start < cls.SIZE:
            cls._raise_short(data, start, end, base)
        values: list[Any] = []
        for run in cls._runs:
            values.extend(run.struct.unpack_from(data, start + run.offset))
        # Constants first, so a wrong magic is reported as such.
        for field in cls._consts:
            if values[field.index] != field.const:
                raise cls._const_error(field, values[field.index], base + start)
        for field in cls._decoders:
            try:
                values[field.index] = field.fmt.decode(values[field.index])
            except BinaryParseError as e:
                raise _decode_error(e, cls.__name__, field, base + start + field.offset) from e
        if cls._init_indices is not None:
            return [values[i] for i in cls._init_indices]
        return values

    @classmethod
    def _raise_short(cls, data: BytesLike, start: int, end: int, base: int) -> NoReturn:
        """A wrong constant that is already readable wins (``b"HTTP/1.1..."`` is not a short frame, it is not
        a frame of this record at all); otherwise the error names the first field that does not fit."""
        available = end - start
        for field in cls._consts:
            if field.offset + field.struct.size <= available:
                actual = field.struct.unpack_from(data, start + field.offset)[0]
                if actual != field.const:
                    raise cls._const_error(field, actual, base + start)
        field = next(f for f in cls._fields if f.offset + f.struct.size > available)
        error = TruncatedDataError(
            f"expected {field.struct.size} bytes, found {max(available - field.offset, 0)}",
            record=cls.__name__,
            field=field.name,
            offset=base + start + field.offset,
        )
        if type(end) is _OpenEnd:
            error.needed = cls.SIZE - available
        raise error

    @classmethod
    def _const_error(cls, field: _Field, actual: Any, record_offset: int) -> UnexpectedConstantError:
        return UnexpectedConstantError(
            f"expected {_show(field.const)}, got {_show(actual)}",
            record=cls.__name__,
            field=field.name,
            offset=record_offset + field.offset,
        )

    def build(self) -> bytes:
        """Encode the record (as a codec, ``Record.build(record)``)."""
        if not self._codec_fields:
            return self._build_fixed()
        parts = [self._build_fixed()]
        for field in self._codec_fields:
            try:
                parts.append(field.codec.build(getattr(self, field.name)))
            except BinaryDataError as e:
                e.within(f"{type(self).__name__}.{field.name}")
                raise
        return b"".join(parts)

    def _build_fixed(self) -> bytes:
        """Encode the fixed-size fields: check the constants, run the encoders, then pack each run."""
        cls = type(self)
        if cls._consts and cls._const_getter(self) != cls._const_values:
            field = next(f for f in cls._consts if getattr(self, f.name) != f.const)
            raise BinaryBuildError(
                f"expected {_show(field.const)}, got {_show(getattr(self, field.name))}",
                record=cls.__name__,
                field=field.name,
            )
        values = cls._getter(self)
        if cls._encoders:
            values = list(values)
            for field in cls._encoders:
                try:
                    values[field.index] = field.fmt.encode(values[field.index])
                except BinaryDataError as e:
                    raise _encode_error(e, cls.__name__, field) from e
        try:
            if len(cls._runs) == 1:
                return cls._runs[0].struct.pack(*values)
            return b"".join([run.struct.pack(*values[run.first : run.first + run.count]) for run in cls._runs])
        except (struct.error, OverflowError) as e:
            raise BinaryBuildError(f"cannot encode: {e}", record=cls.__name__) from e
```

#### parse

```
parse(data: BytesLike) -> Self
```

Parse the record from the start of `data`; trailing bytes are ignored.

Source code in `bytestruct/__init__.py`

```
@classmethod
def parse(cls, data: BytesLike) -> Self:
    """Parse the record from the start of ``data``; trailing bytes are ignored."""
    if cls._codec_fields:
        return cls.read(ByteReader(data))
    return cls._parse(data, 0, len(data), 0)
```

#### parse_stream

```
parse_stream(read: Callable[[int], BytesLike]) -> Self
```

Parse the record from a stream and leave the stream right after it, like CodecBase.parse_stream.

Source code in `bytestruct/__init__.py`

```
@classmethod
def parse_stream(cls, read: Callable[[int], BytesLike]) -> Self:
    """Parse the record from a stream and leave the stream right after it, like :meth:`CodecBase.parse_stream`."""
    return _parse_stream(cls, read)
```

#### parse_stream_async

```
parse_stream_async(read: Callable[[int], Awaitable[BytesLike]]) -> Self
```

parse_stream for an asynchronous `read`, like CodecBase.parse_stream_async.

Source code in `bytestruct/__init__.py`

```
@classmethod
async def parse_stream_async(cls, read: Callable[[int], Awaitable[BytesLike]]) -> Self:
    """:meth:`parse_stream` for an asynchronous ``read``, like :meth:`CodecBase.parse_stream_async`."""
    return await _parse_stream_async(cls, read)
```

#### read

```
read(reader: ByteReader) -> Self
```

Parse the record at the reader's offset and advance past it.

Source code in `bytestruct/__init__.py`

```
@classmethod
def read(cls, reader: ByteReader) -> Self:
    """Parse the record at the reader's offset and advance past it."""
    start = reader.offset
    if not cls._codec_fields:
        record = cls._parse(reader.data, start, reader.end, reader.base)
        reader.offset = start + cls.SIZE
        return record
    values = cls._unpack(reader.data, start, reader.end, reader.base)
    reader.offset = start + cls.SIZE
    for field in cls._codec_fields:
        try:
            values.append(field.codec.read(reader))
        except BinaryDataError as e:
            e.within(f"{cls.__name__}.{field.name}")
            raise
    return cls(*values)
```

#### build

```
build() -> bytes
```

Encode the record (as a codec, `Record.build(record)`).

Source code in `bytestruct/__init__.py`

```
def build(self) -> bytes:
    """Encode the record (as a codec, ``Record.build(record)``)."""
    if not self._codec_fields:
        return self._build_fixed()
    parts = [self._build_fixed()]
    for field in self._codec_fields:
        try:
            parts.append(field.codec.build(getattr(self, field.name)))
        except BinaryDataError as e:
            e.within(f"{type(self).__name__}.{field.name}")
            raise
    return b"".join(parts)
```

### bytestruct.Const

Field annotation metadata: the field must always hold `value`.

A wrong value raises UnexpectedConstantError on parse and BinaryBuildError on build. Only for fields whose value is not converted (numbers, `Bytes`, int enums): parse compares the raw unpacked value.

Source code in `bytestruct/__init__.py`

```
class Const:
    """Field annotation metadata: the field must always hold ``value``.

    A wrong value raises :class:`UnexpectedConstantError` on parse and :class:`BinaryBuildError` on build. Only for
    fields whose value is not converted (numbers, ``Bytes``, int enums): parse compares the raw unpacked value.
    """

    def __init__(self, value: Any) -> None:
        self.value = value
```

## Field formats

### bytestruct.Format

Field annotation metadata: a single-value `struct` code, optionally pinned to a byte order.

`Annotated[int, Format("H")]` is how `u16` is defined. Subclasses define custom fixed-size field types by overriding `decode` (unpacked value -> field value, raising BinaryParseError) and/or `encode` (the reverse, raising BinaryBuildError); only overridden ones are called.

Source code in `bytestruct/__init__.py`

```
class Format:
    """Field annotation metadata: a single-value ``struct`` code, optionally pinned to a byte order.

    ``Annotated[int, Format("H")]`` is how ``u16`` is defined. Subclasses define custom fixed-size field types by
    overriding ``decode`` (unpacked value -> field value, raising :class:`BinaryParseError`) and/or ``encode``
    (the reverse, raising :class:`BinaryBuildError`); only overridden ones are called.
    """

    def __init__(self, code: str, byte_order: Optional[str] = None) -> None:
        self.code = code
        self.byte_order = byte_order

    def decode(self, value: Any) -> Any:
        """Convert the unpacked wire value to the field value."""
        return value

    def encode(self, value: Any) -> Any:
        """Convert the field value to the value to pack."""
        return value
```

#### decode

```
decode(value: Any) -> Any
```

Convert the unpacked wire value to the field value.

Source code in `bytestruct/__init__.py`

```
def decode(self, value: Any) -> Any:
    """Convert the unpacked wire value to the field value."""
    return value
```

#### encode

```
encode(value: Any) -> Any
```

Convert the field value to the value to pack.

Source code in `bytestruct/__init__.py`

```
def encode(self, value: Any) -> Any:
    """Convert the field value to the value to pack."""
    return value
```

### bytestruct.Bytes

Bases: `Format`

A fixed-size raw byte field; building it from a value of any other length is an error.

Source code in `bytestruct/__init__.py`

```
class Bytes(Format):
    """A fixed-size raw byte field; building it from a value of any other length is an error."""

    def __init__(self, size: int) -> None:
        super().__init__(f"{size}s")
        self.size = size

    def encode(self, value: Any) -> Any:
        """Convert the field value to the wire bytes, raising :class:`BinaryBuildError` when it does not fit."""
        if len(value) != self.size:
            raise BinaryBuildError(f"expected {self.size} bytes, got {len(value)}")
        return value

    # As a codec, outside of fixed-size records.
    def read(self, reader: ByteReader) -> bytes:
        """Read the next ``size`` bytes (as a codec, outside of fixed-size records)."""
        return reader.read(self.size)

    def build(self, value: BytesLike) -> bytes:
        """Encode ``value``, which must be exactly ``size`` bytes long (as a codec)."""
        return bytes(self.encode(value))
```

#### encode

```
encode(value: Any) -> Any
```

Convert the field value to the wire bytes, raising BinaryBuildError when it does not fit.

Source code in `bytestruct/__init__.py`

```
def encode(self, value: Any) -> Any:
    """Convert the field value to the wire bytes, raising :class:`BinaryBuildError` when it does not fit."""
    if len(value) != self.size:
        raise BinaryBuildError(f"expected {self.size} bytes, got {len(value)}")
    return value
```

#### read

```
read(reader: ByteReader) -> bytes
```

Read the next `size` bytes (as a codec, outside of fixed-size records).

Source code in `bytestruct/__init__.py`

```
def read(self, reader: ByteReader) -> bytes:
    """Read the next ``size`` bytes (as a codec, outside of fixed-size records)."""
    return reader.read(self.size)
```

#### build

```
build(value: BytesLike) -> bytes
```

Encode `value`, which must be exactly `size` bytes long (as a codec).

Source code in `bytestruct/__init__.py`

```
def build(self, value: BytesLike) -> bytes:
    """Encode ``value``, which must be exactly ``size`` bytes long (as a codec)."""
    return bytes(self.encode(value))
```

### bytestruct.PaddedString

Bases: `Format`

A fixed-size field holding a NUL-padded UTF-8 string of at most `size` bytes.

A string that fills the field has no terminator; a shorter one ends at its first NUL, and the bytes after it are ignored. `errors` is the UTF-8 decoding error handler (e.g. `"replace"` for names cut mid-character). Building NUL-pads the encoded string to the field size.

Source code in `bytestruct/__init__.py`

```
class PaddedString(Format):
    """A fixed-size field holding a NUL-padded UTF-8 string of at most ``size`` bytes.

    A string that fills the field has no terminator; a shorter one ends at its first NUL, and the bytes after it
    are ignored. ``errors`` is the UTF-8 decoding error handler (e.g. ``"replace"`` for names cut mid-character).
    Building NUL-pads the encoded string to the field size.
    """

    def __init__(self, size: int, errors: str = "strict") -> None:
        super().__init__(f"{size}s")
        self.size = size
        self.errors = errors

    def decode(self, value: Any) -> str:
        """Decode the bytes before the first NUL (the whole field when there is none)."""
        end = value.find(b"\0")
        try:
            return (value if end == -1 else value[:end]).decode("utf-8", self.errors)
        except UnicodeDecodeError as e:
            raise BinaryParseError(f"invalid UTF-8 in string field: {e}") from e

    def encode(self, value: Any) -> bytes:
        """Encode the string, raising :class:`BinaryBuildError` when it cannot be encoded, does not fit or contains a
        NUL byte."""
        try:
            encoded = value.encode("utf-8")
        except UnicodeEncodeError as e:
            raise BinaryBuildError(f"cannot encode {value!r}: {e}") from e
        if b"\0" in encoded:  # parse would stop there
            raise BinaryBuildError("string contains a NUL byte")
        if len(encoded) > self.size:
            raise BinaryBuildError(f"string of {len(encoded)} bytes does not fit its {self.size}-byte field")
        return encoded
```

#### decode

```
decode(value: Any) -> str
```

Decode the bytes before the first NUL (the whole field when there is none).

Source code in `bytestruct/__init__.py`

```
def decode(self, value: Any) -> str:
    """Decode the bytes before the first NUL (the whole field when there is none)."""
    end = value.find(b"\0")
    try:
        return (value if end == -1 else value[:end]).decode("utf-8", self.errors)
    except UnicodeDecodeError as e:
        raise BinaryParseError(f"invalid UTF-8 in string field: {e}") from e
```

#### encode

```
encode(value: Any) -> bytes
```

Encode the string, raising BinaryBuildError when it cannot be encoded, does not fit or contains a NUL byte.

Source code in `bytestruct/__init__.py`

```
def encode(self, value: Any) -> bytes:
    """Encode the string, raising :class:`BinaryBuildError` when it cannot be encoded, does not fit or contains a
    NUL byte."""
    try:
        encoded = value.encode("utf-8")
    except UnicodeEncodeError as e:
        raise BinaryBuildError(f"cannot encode {value!r}: {e}") from e
    if b"\0" in encoded:  # parse would stop there
        raise BinaryBuildError("string contains a NUL byte")
    if len(encoded) > self.size:
        raise BinaryBuildError(f"string of {len(encoded)} bytes does not fit its {self.size}-byte field")
    return encoded
```

### bytestruct.Array

Bases: `Format`, `CodecBase[list[Any]]`

A fixed-length array, parsed into a list: `count` numbers of one of the number aliases (`Annotated[list[int], Array(u64, 6)]`) or `count` fixed-size records (`Annotated[list[Point], Array(Point, 6)]`).

Numbers use the record's byte order unless their alias pins one; records keep their own. It is a codec too (`Array(Point, 6).parse(data)`), where unpinned numbers are in `byte_order`.

Source code in `bytestruct/__init__.py`

```
class Array(Format, CodecBase[list[Any]]):
    """A fixed-length array, parsed into a list: ``count`` numbers of one of the number aliases
    (``Annotated[list[int], Array(u64, 6)]``) or ``count`` fixed-size records
    (``Annotated[list[Point], Array(Point, 6)]``).

    Numbers use the record's byte order unless their alias pins one; records keep their own. It is a codec too
    (``Array(Point, 6).parse(data)``), where unpinned numbers are in ``byte_order``.
    """

    def __init__(self, element: Any, count: int, byte_order: str = "<") -> None:
        self.element = element
        self.count = count
        self.record: Optional[type[BinaryStruct]] = None
        if isinstance(element, type) and issubclass(element, BinaryStruct):
            if element._codec_fields:
                raise TypeError(f"Array: {element.__name__} has no fixed size")
            self.record = element
            self.pinned = True
            self.size = element.SIZE * count
        else:
            fmt: Format = get_args(element)[1]
            self.pinned = fmt.byte_order is not None
            self.struct = struct.Struct(f"{fmt.byte_order or byte_order}{count}{fmt.code}")
            self.size = self.struct.size
        super().__init__(f"{self.size}s")

    def in_record(self, byte_order: str) -> "Array":
        """This array with unpinned elements in the enclosing record's ``byte_order``."""
        return self if self.pinned else Array(self.element, self.count, byte_order)

    def decode(self, value: Any) -> list[Any]:
        """Unpack the wire bytes into a list of ``count`` elements."""
        record = self.record
        if record is None:
            return list(self.struct.unpack(value))
        parse, size = record.parse, record.SIZE
        elements: list[Any] = []
        for index in range(self.count):
            try:
                elements.append(parse(value[index * size : (index + 1) * size]))
            except BinaryDataError as e:
                e.within(f"[{index}]")
                _nested(e, index * size)
                raise
        return elements

    def encode(self, value: Any) -> bytes:
        """Convert the field value to the wire bytes, raising :class:`BinaryBuildError` when it does not fit."""
        if len(value) != self.count:
            raise BinaryBuildError(f"expected {self.count} elements, got {len(value)}")
        if self.record is not None:
            parts: list[bytes] = []
            for index, element in enumerate(value):
                try:
                    parts.append(self.record.build(element))
                except BinaryDataError as e:
                    e.within(f"[{index}]")
                    raise
            return b"".join(parts)
        try:
            return self.struct.pack(*value)
        except (struct.error, OverflowError) as e:
            raise BinaryBuildError(f"cannot encode: {e}") from e

    # As a codec, outside of fixed-size records.
    def read(self, reader: ByteReader) -> list[Any]:
        """Read the next ``count`` elements (as a codec, outside of fixed-size records)."""
        start = reader.absolute
        try:
            return self.decode(reader.read(self.size))
        except BinaryParseError as e:
            _nested(e, start)
            raise

    def build(self, value: Sequence[Any]) -> bytes:
        """Encode ``value``, which must hold exactly ``count`` elements (as a codec)."""
        return self.encode(value)
```

#### in_record

```
in_record(byte_order: str) -> Array
```

This array with unpinned elements in the enclosing record's `byte_order`.

Source code in `bytestruct/__init__.py`

```
def in_record(self, byte_order: str) -> "Array":
    """This array with unpinned elements in the enclosing record's ``byte_order``."""
    return self if self.pinned else Array(self.element, self.count, byte_order)
```

#### decode

```
decode(value: Any) -> list[Any]
```

Unpack the wire bytes into a list of `count` elements.

Source code in `bytestruct/__init__.py`

```
def decode(self, value: Any) -> list[Any]:
    """Unpack the wire bytes into a list of ``count`` elements."""
    record = self.record
    if record is None:
        return list(self.struct.unpack(value))
    parse, size = record.parse, record.SIZE
    elements: list[Any] = []
    for index in range(self.count):
        try:
            elements.append(parse(value[index * size : (index + 1) * size]))
        except BinaryDataError as e:
            e.within(f"[{index}]")
            _nested(e, index * size)
            raise
    return elements
```

#### encode

```
encode(value: Any) -> bytes
```

Convert the field value to the wire bytes, raising BinaryBuildError when it does not fit.

Source code in `bytestruct/__init__.py`

```
def encode(self, value: Any) -> bytes:
    """Convert the field value to the wire bytes, raising :class:`BinaryBuildError` when it does not fit."""
    if len(value) != self.count:
        raise BinaryBuildError(f"expected {self.count} elements, got {len(value)}")
    if self.record is not None:
        parts: list[bytes] = []
        for index, element in enumerate(value):
            try:
                parts.append(self.record.build(element))
            except BinaryDataError as e:
                e.within(f"[{index}]")
                raise
        return b"".join(parts)
    try:
        return self.struct.pack(*value)
    except (struct.error, OverflowError) as e:
        raise BinaryBuildError(f"cannot encode: {e}") from e
```

#### read

```
read(reader: ByteReader) -> list[Any]
```

Read the next `count` elements (as a codec, outside of fixed-size records).

Source code in `bytestruct/__init__.py`

```
def read(self, reader: ByteReader) -> list[Any]:
    """Read the next ``count`` elements (as a codec, outside of fixed-size records)."""
    start = reader.absolute
    try:
        return self.decode(reader.read(self.size))
    except BinaryParseError as e:
        _nested(e, start)
        raise
```

#### build

```
build(value: Sequence[Any]) -> bytes
```

Encode `value`, which must hold exactly `count` elements (as a codec).

Source code in `bytestruct/__init__.py`

```
def build(self, value: Sequence[Any]) -> bytes:
    """Encode ``value``, which must hold exactly ``count`` elements (as a codec)."""
    return self.encode(value)
```

### bytestruct.OpenIntEnum

Bases: `IntEnum`

`IntEnum` that maps unknown values to cached pseudo-members instead of raising, so a value from a newer peer (an unknown opcode, status, level, ...) still parses. Declare at least one member.

Source code in `bytestruct/__init__.py`

```
class OpenIntEnum(enum.IntEnum):
    """``IntEnum`` that maps unknown values to cached pseudo-members instead of raising, so a value from a newer
    peer (an unknown opcode, status, level, ...) still parses. Declare at least one member."""

    @classmethod
    def _missing_(cls, value: object) -> Optional["OpenIntEnum"]:
        if not isinstance(value, int):
            return None
        member = int.__new__(cls, value)
        member._name_ = str(value)
        member._value_ = value
        # Registered so the next ``cls(value)`` returns the same object.
        return cast(OpenIntEnum, cls._value2member_map_.setdefault(value, member))
```

## Integer fields

In the record's byte order:

### bytestruct.u8

```
u8 = Annotated[int, Format('B')]
```

An unsigned 8-bit integer field.

### bytestruct.u16

```
u16 = Annotated[int, Format('H')]
```

An unsigned 16-bit integer field, in the record's byte order.

### bytestruct.u32

```
u32 = Annotated[int, Format('I')]
```

An unsigned 32-bit integer field, in the record's byte order.

### bytestruct.u64

```
u64 = Annotated[int, Format('Q')]
```

An unsigned 64-bit integer field, in the record's byte order.

### bytestruct.i8

```
i8 = Annotated[int, Format('b')]
```

A signed 8-bit integer field.

### bytestruct.i16

```
i16 = Annotated[int, Format('h')]
```

A signed 16-bit integer field, in the record's byte order.

### bytestruct.i32

```
i32 = Annotated[int, Format('i')]
```

A signed 32-bit integer field, in the record's byte order.

### bytestruct.i64

```
i64 = Annotated[int, Format('q')]
```

A signed 64-bit integer field, in the record's byte order.

With a pinned byte order:

### bytestruct.u16le

```
u16le = Annotated[int, Format('H', '<')]
```

An unsigned 16-bit integer field, always little-endian.

### bytestruct.u16be

```
u16be = Annotated[int, Format('H', '>')]
```

An unsigned 16-bit integer field, always big-endian.

### bytestruct.u32le

```
u32le = Annotated[int, Format('I', '<')]
```

An unsigned 32-bit integer field, always little-endian.

### bytestruct.u32be

```
u32be = Annotated[int, Format('I', '>')]
```

An unsigned 32-bit integer field, always big-endian.

### bytestruct.u64le

```
u64le = Annotated[int, Format('Q', '<')]
```

An unsigned 64-bit integer field, always little-endian.

### bytestruct.u64be

```
u64be = Annotated[int, Format('Q', '>')]
```

An unsigned 64-bit integer field, always big-endian.

### bytestruct.i16le

```
i16le = Annotated[int, Format('h', '<')]
```

A signed 16-bit integer field, always little-endian.

### bytestruct.i16be

```
i16be = Annotated[int, Format('h', '>')]
```

A signed 16-bit integer field, always big-endian.

### bytestruct.i32le

```
i32le = Annotated[int, Format('i', '<')]
```

A signed 32-bit integer field, always little-endian.

### bytestruct.i32be

```
i32be = Annotated[int, Format('i', '>')]
```

A signed 32-bit integer field, always big-endian.

### bytestruct.i64le

```
i64le = Annotated[int, Format('q', '<')]
```

A signed 64-bit integer field, always little-endian.

### bytestruct.i64be

```
i64be = Annotated[int, Format('q', '>')]
```

A signed 64-bit integer field, always big-endian.

## Float fields

### bytestruct.f32

```
f32 = Annotated[float, Format('f')]
```

An IEEE 754 single-precision float field, in the record's byte order.

### bytestruct.f64

```
f64 = Annotated[float, Format('d')]
```

An IEEE 754 double-precision float field, in the record's byte order.

### bytestruct.f32le

```
f32le = Annotated[float, Format('f', '<')]
```

An IEEE 754 single-precision float field, always little-endian.

### bytestruct.f32be

```
f32be = Annotated[float, Format('f', '>')]
```

An IEEE 754 single-precision float field, always big-endian.

### bytestruct.f64le

```
f64le = Annotated[float, Format('d', '<')]
```

An IEEE 754 double-precision float field, always little-endian.

### bytestruct.f64be

```
f64be = Annotated[float, Format('d', '>')]
```

An IEEE 754 double-precision float field, always big-endian.

## UUID and IP address fields

### bytestruct.uuid_t

```
uuid_t = Annotated[uuid.UUID, Uuid()]
```

A 16-byte UUID field, parsed into a `uuid.UUID`.

### bytestruct.ipv4

```
ipv4 = Annotated[ipaddress.IPv4Address, IPAddress(4)]
```

A 4-byte IPv4 address field, parsed into an `ipaddress.IPv4Address`.

### bytestruct.ipv6

```
ipv6 = Annotated[ipaddress.IPv6Address, IPAddress(6)]
```

A 16-byte IPv6 address field, parsed into an `ipaddress.IPv6Address`.
