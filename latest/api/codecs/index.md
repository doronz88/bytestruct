# Codecs

Codecs describe variable-length data: each has a `read(reader)` and a `build(value)`. The [Codecs guide](https://doronz88.github.io/bytestruct/latest/codecs/index.md) explains them with examples, [Streams](https://doronz88.github.io/bytestruct/latest/streams/index.md) covers `parse_stream`, and [Extending bytestruct](https://doronz88.github.io/bytestruct/latest/extending/index.md) covers writing your own.

## The protocol

### bytestruct.Codec

Bases: `Protocol[T]`

Parses one wire value from a ByteReader (`read`) and encodes one (`build`).

Anything with these two methods is a codec: the combinators below, the scalars (`U32_LE`, ...), `Bytes(n)`, and BinaryStruct record classes. Errors raised inside a nested value record the enclosing cases, elements and fields in `BinaryDataError.path`.

Source code in `bytestruct/__init__.py`

```
class Codec(Protocol[T]):
    """Parses one wire value from a :class:`ByteReader` (``read``) and encodes one (``build``).

    Anything with these two methods is a codec: the combinators below, the scalars (``U32_LE``, ...), ``Bytes(n)``,
    and :class:`BinaryStruct` record classes. Errors raised inside a nested value record the enclosing cases,
    elements and fields in :attr:`BinaryDataError.path`.
    """

    # Attributes rather than methods, so that a record class (whose ``build`` is an instance method, called as
    # ``Record.build(record)``) is a codec too.
    @property
    def read(self) -> Callable[[ByteReader], T]: ...

    @property
    def build(self) -> Callable[[T], bytes]: ...
```

### bytestruct.CodecBase

Bases: `Generic[T]`

Base of the combinators: a codec with the `parse`, `parse_stream` and `parse_stream_async` shortcuts.

Source code in `bytestruct/__init__.py`

```
class CodecBase(Generic[T]):
    """Base of the combinators: a codec with the ``parse``, ``parse_stream`` and ``parse_stream_async`` shortcuts."""

    def read(self, reader: ByteReader) -> T:
        """Parse one value at the reader's offset and advance past it."""
        raise NotImplementedError

    def build(self, value: T) -> bytes:
        """Encode ``value`` (raising :class:`BinaryBuildError` when it cannot be encoded)."""
        raise NotImplementedError

    def parse(self, data: BytesLike) -> T:
        """Parse the value from the start of ``data``; trailing bytes are ignored."""
        return self.read(ByteReader(data))

    def parse_stream(self, read: Callable[[int], BytesLike]) -> T:
        """Parse one value from a stream, consuming exactly its bytes.

        ``read(size)`` returns up to ``size`` bytes, and ``b""`` at the end of the stream (e.g. a binary file's
        ``read``). The value is parsed from the bytes read so far; while it extends past them, exactly the missing
        bytes are read and it is parsed again, so the stream is left right after the value. A value that needs more
        than the stream holds raises :class:`TruncatedDataError`. A greedy value (``GREEDY_BYTES``, ...) has no end
        in a stream, so it can only be parsed inside a :class:`Prefixed`. A C string is read on a byte at a time.

        It is slower than reading the bytes by hand and calling :meth:`parse`: a value with a variable part is
        parsed at least twice (see the Streams guide for measurements).
        """
        return _parse_stream(self, read)

    async def parse_stream_async(self, read: Callable[[int], Awaitable[BytesLike]]) -> T:
        """:meth:`parse_stream` for an asynchronous ``read``, such as ``asyncio.StreamReader.readexactly``.

        ``await read(size)`` returns up to ``size`` bytes (``readexactly`` returns all of them, or raises
        ``IncompleteReadError``, which is left to propagate), and ``b""`` at the end of the stream.
        """
        return await _parse_stream_async(self, read)
```

#### read

```
read(reader: ByteReader) -> T
```

Parse one value at the reader's offset and advance past it.

Source code in `bytestruct/__init__.py`

```
def read(self, reader: ByteReader) -> T:
    """Parse one value at the reader's offset and advance past it."""
    raise NotImplementedError
```

#### build

```
build(value: T) -> bytes
```

Encode `value` (raising BinaryBuildError when it cannot be encoded).

Source code in `bytestruct/__init__.py`

```
def build(self, value: T) -> bytes:
    """Encode ``value`` (raising :class:`BinaryBuildError` when it cannot be encoded)."""
    raise NotImplementedError
```

#### parse

```
parse(data: BytesLike) -> T
```

Parse the value from the start of `data`; trailing bytes are ignored.

Source code in `bytestruct/__init__.py`

```
def parse(self, data: BytesLike) -> T:
    """Parse the value from the start of ``data``; trailing bytes are ignored."""
    return self.read(ByteReader(data))
```

#### parse_stream

```
parse_stream(read: Callable[[int], BytesLike]) -> T
```

Parse one value from a stream, consuming exactly its bytes.

`read(size)` returns up to `size` bytes, and `b""` at the end of the stream (e.g. a binary file's `read`). The value is parsed from the bytes read so far; while it extends past them, exactly the missing bytes are read and it is parsed again, so the stream is left right after the value. A value that needs more than the stream holds raises TruncatedDataError. A greedy value (`GREEDY_BYTES`, ...) has no end in a stream, so it can only be parsed inside a Prefixed. A C string is read on a byte at a time.

It is slower than reading the bytes by hand and calling parse: a value with a variable part is parsed at least twice (see the Streams guide for measurements).

Source code in `bytestruct/__init__.py`

```
def parse_stream(self, read: Callable[[int], BytesLike]) -> T:
    """Parse one value from a stream, consuming exactly its bytes.

    ``read(size)`` returns up to ``size`` bytes, and ``b""`` at the end of the stream (e.g. a binary file's
    ``read``). The value is parsed from the bytes read so far; while it extends past them, exactly the missing
    bytes are read and it is parsed again, so the stream is left right after the value. A value that needs more
    than the stream holds raises :class:`TruncatedDataError`. A greedy value (``GREEDY_BYTES``, ...) has no end
    in a stream, so it can only be parsed inside a :class:`Prefixed`. A C string is read on a byte at a time.

    It is slower than reading the bytes by hand and calling :meth:`parse`: a value with a variable part is
    parsed at least twice (see the Streams guide for measurements).
    """
    return _parse_stream(self, read)
```

#### parse_stream_async

```
parse_stream_async(read: Callable[[int], Awaitable[BytesLike]]) -> T
```

parse_stream for an asynchronous `read`, such as `asyncio.StreamReader.readexactly`.

`await read(size)` returns up to `size` bytes (`readexactly` returns all of them, or raises `IncompleteReadError`, which is left to propagate), and `b""` at the end of the stream.

Source code in `bytestruct/__init__.py`

```
async def parse_stream_async(self, read: Callable[[int], Awaitable[BytesLike]]) -> T:
    """:meth:`parse_stream` for an asynchronous ``read``, such as ``asyncio.StreamReader.readexactly``.

    ``await read(size)`` returns up to ``size`` bytes (``readexactly`` returns all of them, or raises
    ``IncompleteReadError``, which is left to propagate), and ``b""`` at the end of the stream.
    """
    return await _parse_stream_async(self, read)
```

## Scalars

### bytestruct.Scalar

Bases: `Struct`

A `struct.Struct` holding a single value, usable as a codec and with `ByteReader.unpack_one`.

Source code in `bytestruct/__init__.py`

```
class Scalar(struct.Struct):
    """A ``struct.Struct`` holding a single value, usable as a codec and with ``ByteReader.unpack_one``."""

    def read(self, reader: ByteReader) -> Any:
        """Parse the value at the reader's offset and advance past it."""
        return reader.unpack_one(self)

    def parse(self, data: BytesLike) -> Any:
        """Parse the value from the start of ``data``; trailing bytes are ignored."""
        return self.read(ByteReader(data))

    def parse_stream(self, read: Callable[[int], BytesLike]) -> Any:
        """Parse the value from a stream and leave the stream right after it, like :meth:`CodecBase.parse_stream`."""
        return _parse_stream(self, read)

    async def parse_stream_async(self, read: Callable[[int], Awaitable[BytesLike]]) -> Any:
        """:meth:`parse_stream` for an asynchronous ``read``, like :meth:`CodecBase.parse_stream_async`."""
        return await _parse_stream_async(self, read)

    def build(self, value: Any) -> bytes:
        """Pack ``value``; out-of-range or wrongly-typed values raise :class:`BinaryBuildError`."""
        try:
            return self.pack(value)
        except (struct.error, OverflowError) as e:
            raise BinaryBuildError(f"cannot encode {value!r}: {e}") from e
```

#### read

```
read(reader: ByteReader) -> Any
```

Parse the value at the reader's offset and advance past it.

Source code in `bytestruct/__init__.py`

```
def read(self, reader: ByteReader) -> Any:
    """Parse the value at the reader's offset and advance past it."""
    return reader.unpack_one(self)
```

#### parse

```
parse(data: BytesLike) -> Any
```

Parse the value from the start of `data`; trailing bytes are ignored.

Source code in `bytestruct/__init__.py`

```
def parse(self, data: BytesLike) -> Any:
    """Parse the value from the start of ``data``; trailing bytes are ignored."""
    return self.read(ByteReader(data))
```

#### parse_stream

```
parse_stream(read: Callable[[int], BytesLike]) -> Any
```

Parse the value from a stream and leave the stream right after it, like CodecBase.parse_stream.

Source code in `bytestruct/__init__.py`

```
def parse_stream(self, read: Callable[[int], BytesLike]) -> Any:
    """Parse the value from a stream and leave the stream right after it, like :meth:`CodecBase.parse_stream`."""
    return _parse_stream(self, read)
```

#### parse_stream_async

```
parse_stream_async(read: Callable[[int], Awaitable[BytesLike]]) -> Any
```

parse_stream for an asynchronous `read`, like CodecBase.parse_stream_async.

Source code in `bytestruct/__init__.py`

```
async def parse_stream_async(self, read: Callable[[int], Awaitable[BytesLike]]) -> Any:
    """:meth:`parse_stream` for an asynchronous ``read``, like :meth:`CodecBase.parse_stream_async`."""
    return await _parse_stream_async(self, read)
```

#### build

```
build(value: Any) -> bytes
```

Pack `value`; out-of-range or wrongly-typed values raise BinaryBuildError.

Source code in `bytestruct/__init__.py`

```
def build(self, value: Any) -> bytes:
    """Pack ``value``; out-of-range or wrongly-typed values raise :class:`BinaryBuildError`."""
    try:
        return self.pack(value)
    except (struct.error, OverflowError) as e:
        raise BinaryBuildError(f"cannot encode {value!r}: {e}") from e
```

### bytestruct.U8

```
U8 = Scalar('B')
```

An unsigned 8-bit integer.

### bytestruct.U16_LE

```
U16_LE = Scalar('<H')
```

A little-endian unsigned 16-bit integer.

### bytestruct.U16_BE

```
U16_BE = Scalar('>H')
```

A big-endian unsigned 16-bit integer.

### bytestruct.U32_LE

```
U32_LE = Scalar('<I')
```

A little-endian unsigned 32-bit integer.

### bytestruct.U32_BE

```
U32_BE = Scalar('>I')
```

A big-endian unsigned 32-bit integer.

### bytestruct.U64_LE

```
U64_LE = Scalar('<Q')
```

A little-endian unsigned 64-bit integer.

### bytestruct.U64_BE

```
U64_BE = Scalar('>Q')
```

A big-endian unsigned 64-bit integer.

### bytestruct.I16_LE

```
I16_LE = Scalar('<h')
```

A little-endian signed 16-bit integer.

### bytestruct.I16_BE

```
I16_BE = Scalar('>h')
```

A big-endian signed 16-bit integer.

### bytestruct.I32_LE

```
I32_LE = Scalar('<i')
```

A little-endian signed 32-bit integer.

### bytestruct.I32_BE

```
I32_BE = Scalar('>i')
```

A big-endian signed 32-bit integer.

### bytestruct.I64_LE

```
I64_LE = Scalar('<q')
```

A little-endian signed 64-bit integer.

### bytestruct.I64_BE

```
I64_BE = Scalar('>q')
```

A big-endian signed 64-bit integer.

### bytestruct.F32_LE

```
F32_LE = Scalar('<f')
```

A little-endian IEEE 754 single.

### bytestruct.F32_BE

```
F32_BE = Scalar('>f')
```

A big-endian IEEE 754 single.

### bytestruct.F64_LE

```
F64_LE = Scalar('<d')
```

A little-endian IEEE 754 double.

### bytestruct.F64_BE

```
F64_BE = Scalar('>d')
```

A big-endian IEEE 754 double.

## Leaves

### bytestruct.CString

Bases: `CodecBase[str]`

A NUL-terminated UTF-8 string. Building one with an embedded NUL (the peer would stop there) is an error.

`errors` is the UTF-8 decoding error handler (e.g. `"replace"` for names cut mid-character).

Source code in `bytestruct/__init__.py`

```
class CString(CodecBase[str]):
    """A NUL-terminated UTF-8 string. Building one with an embedded NUL (the peer would stop there) is an error.

    ``errors`` is the UTF-8 decoding error handler (e.g. ``"replace"`` for names cut mid-character).
    """

    def __init__(self, errors: str = "strict") -> None:
        self.errors = errors

    def read(self, reader: ByteReader) -> str:
        """Parse one value at the reader's offset and advance past it."""
        start = reader.absolute
        raw = reader.read_cstring()
        try:
            return raw.decode("utf-8", self.errors)
        except UnicodeDecodeError as e:
            raise BinaryParseError(f"invalid UTF-8 in C string: {e}", offset=start) from e

    def build(self, value: str) -> bytes:
        """Encode ``value``, raising :class:`BinaryBuildError` when it cannot be encoded."""
        if "\0" in value:
            raise BinaryBuildError(f"embedded NUL in {value!r}")
        try:
            return value.encode("utf-8") + b"\0"
        except UnicodeEncodeError as e:
            raise BinaryBuildError(f"cannot encode {value!r}: {e}") from e
```

#### read

```
read(reader: ByteReader) -> str
```

Parse one value at the reader's offset and advance past it.

Source code in `bytestruct/__init__.py`

```
def read(self, reader: ByteReader) -> str:
    """Parse one value at the reader's offset and advance past it."""
    start = reader.absolute
    raw = reader.read_cstring()
    try:
        return raw.decode("utf-8", self.errors)
    except UnicodeDecodeError as e:
        raise BinaryParseError(f"invalid UTF-8 in C string: {e}", offset=start) from e
```

#### build

```
build(value: str) -> bytes
```

Encode `value`, raising BinaryBuildError when it cannot be encoded.

Source code in `bytestruct/__init__.py`

```
def build(self, value: str) -> bytes:
    """Encode ``value``, raising :class:`BinaryBuildError` when it cannot be encoded."""
    if "\0" in value:
        raise BinaryBuildError(f"embedded NUL in {value!r}")
    try:
        return value.encode("utf-8") + b"\0"
    except UnicodeEncodeError as e:
        raise BinaryBuildError(f"cannot encode {value!r}: {e}") from e
```

### bytestruct.CSTRING

```
CSTRING = CString()
```

A strict CString codec.

### bytestruct.GreedyBytes

Bases: `CodecBase[bytes]`

Every remaining byte (of the enclosing Prefixed, or of the buffer).

Source code in `bytestruct/__init__.py`

```
class GreedyBytes(CodecBase[bytes]):
    """Every remaining byte (of the enclosing :class:`Prefixed`, or of the buffer)."""

    def read(self, reader: ByteReader) -> bytes:
        """Parse one value at the reader's offset and advance past it."""
        return reader.read_all()

    def build(self, value: BytesLike) -> bytes:
        """Encode ``value``, raising :class:`BinaryBuildError` when it cannot be encoded."""
        return bytes(value)
```

#### read

```
read(reader: ByteReader) -> bytes
```

Parse one value at the reader's offset and advance past it.

Source code in `bytestruct/__init__.py`

```
def read(self, reader: ByteReader) -> bytes:
    """Parse one value at the reader's offset and advance past it."""
    return reader.read_all()
```

#### build

```
build(value: BytesLike) -> bytes
```

Encode `value`, raising BinaryBuildError when it cannot be encoded.

Source code in `bytestruct/__init__.py`

```
def build(self, value: BytesLike) -> bytes:
    """Encode ``value``, raising :class:`BinaryBuildError` when it cannot be encoded."""
    return bytes(value)
```

### bytestruct.GREEDY_BYTES

```
GREEDY_BYTES = GreedyBytes()
```

The GreedyBytes codec.

### bytestruct.GreedyString

Bases: `CodecBase[str]`

Every remaining byte (of the enclosing Prefixed, or of the buffer), as a UTF-8 string.

`Prefixed(U16_BE, GREEDY_STRING)` is a length-prefixed string (construct's `PascalString`). `errors` is the UTF-8 decoding error handler (e.g. `"replace"`).

Source code in `bytestruct/__init__.py`

```
class GreedyString(CodecBase[str]):
    """Every remaining byte (of the enclosing :class:`Prefixed`, or of the buffer), as a UTF-8 string.

    ``Prefixed(U16_BE, GREEDY_STRING)`` is a length-prefixed string (construct's ``PascalString``). ``errors``
    is the UTF-8 decoding error handler (e.g. ``"replace"``).
    """

    def __init__(self, errors: str = "strict") -> None:
        self.errors = errors

    def read(self, reader: ByteReader) -> str:
        """Parse one value at the reader's offset and advance past it."""
        start = reader.absolute
        try:
            return reader.read_all().decode("utf-8", self.errors)
        except UnicodeDecodeError as e:
            raise BinaryParseError(f"invalid UTF-8 in string: {e}", offset=start) from e

    def build(self, value: str) -> bytes:
        """Encode ``value``, raising :class:`BinaryBuildError` when it cannot be encoded."""
        try:
            return value.encode("utf-8")
        except UnicodeEncodeError as e:
            raise BinaryBuildError(f"cannot encode {value!r}: {e}") from e
```

#### read

```
read(reader: ByteReader) -> str
```

Parse one value at the reader's offset and advance past it.

Source code in `bytestruct/__init__.py`

```
def read(self, reader: ByteReader) -> str:
    """Parse one value at the reader's offset and advance past it."""
    start = reader.absolute
    try:
        return reader.read_all().decode("utf-8", self.errors)
    except UnicodeDecodeError as e:
        raise BinaryParseError(f"invalid UTF-8 in string: {e}", offset=start) from e
```

#### build

```
build(value: str) -> bytes
```

Encode `value`, raising BinaryBuildError when it cannot be encoded.

Source code in `bytestruct/__init__.py`

```
def build(self, value: str) -> bytes:
    """Encode ``value``, raising :class:`BinaryBuildError` when it cannot be encoded."""
    try:
        return value.encode("utf-8")
    except UnicodeEncodeError as e:
        raise BinaryBuildError(f"cannot encode {value!r}: {e}") from e
```

### bytestruct.GREEDY_STRING

```
GREEDY_STRING = GreedyString()
```

A strict GreedyString codec.

### bytestruct.Pass

Bases: `CodecBase[None]`

No bytes; parses to `None`.

Source code in `bytestruct/__init__.py`

```
class Pass(CodecBase[None]):
    """No bytes; parses to ``None``."""

    def read(self, reader: ByteReader) -> None:
        """Parse one value at the reader's offset and advance past it."""
        return None

    def build(self, value: None) -> bytes:
        """Encode ``value``, raising :class:`BinaryBuildError` when it cannot be encoded."""
        return b""
```

#### read

```
read(reader: ByteReader) -> None
```

Parse one value at the reader's offset and advance past it.

Source code in `bytestruct/__init__.py`

```
def read(self, reader: ByteReader) -> None:
    """Parse one value at the reader's offset and advance past it."""
    return None
```

#### build

```
build(value: None) -> bytes
```

Encode `value`, raising BinaryBuildError when it cannot be encoded.

Source code in `bytestruct/__init__.py`

```
def build(self, value: None) -> bytes:
    """Encode ``value``, raising :class:`BinaryBuildError` when it cannot be encoded."""
    return b""
```

### bytestruct.PASS

```
PASS = Pass()
```

The Pass codec.

## Combinators

### bytestruct.Prefixed

Bases: `CodecBase[T]`

`inner`, confined to the byte count that `length` precedes it with.

Source code in `bytestruct/__init__.py`

```
class Prefixed(CodecBase[T]):
    """``inner``, confined to the byte count that ``length`` precedes it with."""

    def __init__(self, length: Scalar, inner: Codec[T]) -> None:
        self.length = length
        self.inner = inner

    def read(self, reader: ByteReader) -> T:
        """Parse one value at the reader's offset and advance past it."""
        size = reader.unpack_one(self.length)
        end = reader.end
        stop = reader.offset + size
        if not reader.offset <= stop <= end:
            raise reader._invalid_size(size)
        reader.end = stop  # cheaper than a sub-reader
        try:
            return self.inner.read(reader)
        finally:
            reader.end = end
            reader.offset = stop

    def build(self, value: T) -> bytes:
        """Encode ``value``, raising :class:`BinaryBuildError` when it cannot be encoded."""
        body = self.inner.build(value)
        try:
            return self.length.pack(len(body)) + body
        except struct.error as e:
            raise BinaryBuildError(f"cannot encode a length of {len(body)}: {e}") from e
```

#### read

```
read(reader: ByteReader) -> T
```

Parse one value at the reader's offset and advance past it.

Source code in `bytestruct/__init__.py`

```
def read(self, reader: ByteReader) -> T:
    """Parse one value at the reader's offset and advance past it."""
    size = reader.unpack_one(self.length)
    end = reader.end
    stop = reader.offset + size
    if not reader.offset <= stop <= end:
        raise reader._invalid_size(size)
    reader.end = stop  # cheaper than a sub-reader
    try:
        return self.inner.read(reader)
    finally:
        reader.end = end
        reader.offset = stop
```

#### build

```
build(value: T) -> bytes
```

Encode `value`, raising BinaryBuildError when it cannot be encoded.

Source code in `bytestruct/__init__.py`

```
def build(self, value: T) -> bytes:
    """Encode ``value``, raising :class:`BinaryBuildError` when it cannot be encoded."""
    body = self.inner.build(value)
    try:
        return self.length.pack(len(body)) + body
    except struct.error as e:
        raise BinaryBuildError(f"cannot encode a length of {len(body)}: {e}") from e
```

### bytestruct.Aligned

Bases: `CodecBase[T]`

`inner`, followed by NUL padding to a multiple of `modulus` bytes counted from where it starts.

Source code in `bytestruct/__init__.py`

```
class Aligned(CodecBase[T]):
    """``inner``, followed by NUL padding to a multiple of ``modulus`` bytes counted from where it starts."""

    def __init__(self, modulus: int, inner: Codec[T]) -> None:
        self.modulus = modulus
        self.inner = inner
        self._padding = [bytes(size) for size in range(modulus)]

    def read(self, reader: ByteReader) -> T:
        """Parse one value at the reader's offset and advance past it."""
        start = reader.offset
        value = self.inner.read(reader)
        reader.skip(-(reader.offset - start) % self.modulus)
        return value

    def build(self, value: T) -> bytes:
        """Encode ``value``, raising :class:`BinaryBuildError` when it cannot be encoded."""
        data = self.inner.build(value)
        return data + self._padding[-len(data) % self.modulus]
```

#### read

```
read(reader: ByteReader) -> T
```

Parse one value at the reader's offset and advance past it.

Source code in `bytestruct/__init__.py`

```
def read(self, reader: ByteReader) -> T:
    """Parse one value at the reader's offset and advance past it."""
    start = reader.offset
    value = self.inner.read(reader)
    reader.skip(-(reader.offset - start) % self.modulus)
    return value
```

#### build

```
build(value: T) -> bytes
```

Encode `value`, raising BinaryBuildError when it cannot be encoded.

Source code in `bytestruct/__init__.py`

```
def build(self, value: T) -> bytes:
    """Encode ``value``, raising :class:`BinaryBuildError` when it cannot be encoded."""
    data = self.inner.build(value)
    return data + self._padding[-len(data) % self.modulus]
```

### bytestruct.PrefixedArray

Bases: `CodecBase[list[T]]`

An element count in `count`, followed by that many `element`s.

Source code in `bytestruct/__init__.py`

```
class PrefixedArray(CodecBase[list[T]]):
    """An element count in ``count``, followed by that many ``element``s."""

    def __init__(self, count: Scalar, element: Codec[T]) -> None:
        self.count = count
        self.element = element

    def read(self, reader: ByteReader) -> list[T]:
        """Parse one value at the reader's offset and advance past it."""
        count = reader.unpack_one(self.count)
        read = self.element.read
        result: list[T] = []
        try:
            for _ in range(count):
                result.append(read(reader))
        except BinaryDataError as e:
            e.within(f"[{len(result)}]")
            raise
        return result

    def build(self, value: list[T]) -> bytes:
        """Encode ``value``, raising :class:`BinaryBuildError` when it cannot be encoded."""
        build = self.element.build
        parts = [self.count.build(len(value))]
        for index, element in enumerate(value):
            try:
                parts.append(build(element))
            except BinaryDataError as e:
                e.within(f"[{index}]")
                raise
        return b"".join(parts)
```

#### read

```
read(reader: ByteReader) -> list[T]
```

Parse one value at the reader's offset and advance past it.

Source code in `bytestruct/__init__.py`

```
def read(self, reader: ByteReader) -> list[T]:
    """Parse one value at the reader's offset and advance past it."""
    count = reader.unpack_one(self.count)
    read = self.element.read
    result: list[T] = []
    try:
        for _ in range(count):
            result.append(read(reader))
    except BinaryDataError as e:
        e.within(f"[{len(result)}]")
        raise
    return result
```

#### build

```
build(value: list[T]) -> bytes
```

Encode `value`, raising BinaryBuildError when it cannot be encoded.

Source code in `bytestruct/__init__.py`

```
def build(self, value: list[T]) -> bytes:
    """Encode ``value``, raising :class:`BinaryBuildError` when it cannot be encoded."""
    build = self.element.build
    parts = [self.count.build(len(value))]
    for index, element in enumerate(value):
        try:
            parts.append(build(element))
        except BinaryDataError as e:
            e.within(f"[{index}]")
            raise
    return b"".join(parts)
```

### bytestruct.Tuple

Bases: `CodecBase[tuple[Any, ...]]`

Consecutive values of different codecs, parsed into a tuple.

Source code in `bytestruct/__init__.py`

```
class Tuple(CodecBase[tuple[Any, ...]]):
    """Consecutive values of different codecs, parsed into a tuple."""

    def __init__(self, *codecs: Codec[Any]) -> None:
        self.codecs = codecs

    def read(self, reader: ByteReader) -> tuple[Any, ...]:
        """Parse one value at the reader's offset and advance past it."""
        return tuple([codec.read(reader) for codec in self.codecs])

    def build(self, value: tuple[Any, ...]) -> bytes:
        """Encode ``value``, raising :class:`BinaryBuildError` when it cannot be encoded."""
        codecs = self.codecs
        if len(value) != len(codecs):
            raise BinaryBuildError(f"expected {len(codecs)} values, got {len(value)}")
        if len(codecs) == 2:  # the common (key, value) pair, without a join
            return codecs[0].build(value[0]) + codecs[1].build(value[1])
        return b"".join([codec.build(item) for codec, item in zip(codecs, value)])
```

#### read

```
read(reader: ByteReader) -> tuple[Any, ...]
```

Parse one value at the reader's offset and advance past it.

Source code in `bytestruct/__init__.py`

```
def read(self, reader: ByteReader) -> tuple[Any, ...]:
    """Parse one value at the reader's offset and advance past it."""
    return tuple([codec.read(reader) for codec in self.codecs])
```

#### build

```
build(value: tuple[Any, ...]) -> bytes
```

Encode `value`, raising BinaryBuildError when it cannot be encoded.

Source code in `bytestruct/__init__.py`

```
def build(self, value: tuple[Any, ...]) -> bytes:
    """Encode ``value``, raising :class:`BinaryBuildError` when it cannot be encoded."""
    codecs = self.codecs
    if len(value) != len(codecs):
        raise BinaryBuildError(f"expected {len(codecs)} values, got {len(value)}")
    if len(codecs) == 2:  # the common (key, value) pair, without a join
        return codecs[0].build(value[0]) + codecs[1].build(value[1])
    return b"".join([codec.build(item) for codec, item in zip(codecs, value)])
```

### bytestruct.Switch

Bases: `CodecBase[tuple[Any, Any]]`

A `tag`, followed by a value in the codec it selects from `cases`; parses to `(tag, value)`.

A tag without a case uses `default`, or is an error when there is none.

Source code in `bytestruct/__init__.py`

```
class Switch(CodecBase[tuple[Any, Any]]):
    """A ``tag``, followed by a value in the codec it selects from ``cases``; parses to ``(tag, value)``.

    A tag without a case uses ``default``, or is an error when there is none.
    """

    def __init__(self, tag: Scalar, cases: Mapping[Any, Codec[Any]], *, default: Optional[Codec[Any]] = None) -> None:
        self.tag = tag
        self.cases = dict(cases)
        self.default = default
        self._names = {key: getattr(key, "name", None) or _show(key) for key in self.cases}

    def read(self, reader: ByteReader) -> tuple[Any, Any]:
        """Parse one value at the reader's offset and advance past it."""
        start = reader.absolute
        tag = reader.unpack_one(self.tag)
        case = self.cases.get(tag, self.default)
        if case is None:
            raise BinaryParseError(f"unknown tag {_show(tag)}", offset=start)
        try:
            return tag, case.read(reader)
        except BinaryDataError as e:
            e.within(self._names.get(tag) or _show(tag))
            raise

    def build(self, value: tuple[Any, Any]) -> bytes:
        """Encode ``value``, raising :class:`BinaryBuildError` when it cannot be encoded."""
        tag, item = value
        case = self.cases.get(tag, self.default)
        if case is None:
            raise BinaryBuildError(f"unknown tag {_show(tag)}")
        head = self.tag.build(tag)
        try:
            return head + case.build(item)
        except BinaryDataError as e:
            e.within(self._names.get(tag) or _show(tag))
            raise
```

#### read

```
read(reader: ByteReader) -> tuple[Any, Any]
```

Parse one value at the reader's offset and advance past it.

Source code in `bytestruct/__init__.py`

```
def read(self, reader: ByteReader) -> tuple[Any, Any]:
    """Parse one value at the reader's offset and advance past it."""
    start = reader.absolute
    tag = reader.unpack_one(self.tag)
    case = self.cases.get(tag, self.default)
    if case is None:
        raise BinaryParseError(f"unknown tag {_show(tag)}", offset=start)
    try:
        return tag, case.read(reader)
    except BinaryDataError as e:
        e.within(self._names.get(tag) or _show(tag))
        raise
```

#### build

```
build(value: tuple[Any, Any]) -> bytes
```

Encode `value`, raising BinaryBuildError when it cannot be encoded.

Source code in `bytestruct/__init__.py`

```
def build(self, value: tuple[Any, Any]) -> bytes:
    """Encode ``value``, raising :class:`BinaryBuildError` when it cannot be encoded."""
    tag, item = value
    case = self.cases.get(tag, self.default)
    if case is None:
        raise BinaryBuildError(f"unknown tag {_show(tag)}")
    head = self.tag.build(tag)
    try:
        return head + case.build(item)
    except BinaryDataError as e:
        e.within(self._names.get(tag) or _show(tag))
        raise
```
