# ByteReader

The cursor every codec reads from, for parsing formats by hand. The [ByteReader guide](https://doronz88.github.io/bytestruct/latest/byte-reader/index.md) explains it with examples.

### bytestruct.ByteReader

Sequential reader over the window `data[offset:end]` of an in-memory buffer; every `read*`/`unpack*` returns exactly what was asked for or raises TruncatedDataError.

Readers made by sub share `data` (nothing is copied) and have a narrower `end`. `base` is the absolute offset of `data[0]` in the outermost buffer, so errors report absolute offsets.

Source code in `bytestruct/__init__.py`

```
class ByteReader:
    """Sequential reader over the window ``data[offset:end]`` of an in-memory buffer; every ``read*``/``unpack*``
    returns exactly what was asked for or raises :class:`TruncatedDataError`.

    Readers made by :meth:`sub` share ``data`` (nothing is copied) and have a narrower ``end``. ``base`` is the
    absolute offset of ``data[0]`` in the outermost buffer, so errors report absolute offsets.
    """

    __slots__ = ("base", "data", "end", "offset")

    def __init__(self, data: BytesLike, offset: int = 0, base: int = 0) -> None:
        self.data = data if type(data) is bytes else bytes(data)
        self.base = base
        self.end = len(self.data)
        if not 0 <= offset <= self.end:  # offsets often come from the wire
            raise BinaryParseError(f"invalid offset {offset} in {self.end} bytes", offset=base)
        self.offset = offset

    @property
    def remaining(self) -> int:
        """The number of bytes left before ``end``."""
        return self.end - self.offset

    @property
    def absolute(self) -> int:
        """The current position as an absolute offset in the outermost buffer."""
        return self.base + self.offset

    def _invalid_size(self, size: int) -> BinaryParseError:
        if size < 0:  # a length computed from wire data
            return BinaryParseError(f"invalid size {size}", offset=self.absolute)
        return TruncatedDataError(f"expected {size} bytes, found {self.remaining}", offset=self.absolute)

    def read(self, size: int) -> bytes:
        """Consume and return the next ``size`` bytes."""
        offset = self.offset
        if not 0 <= size <= self.end - offset:
            raise self._invalid_size(size)
        self.offset = offset + size
        return self.data[offset : offset + size]

    def skip(self, size: int) -> None:
        """Consume the next ``size`` bytes without returning them."""
        if not 0 <= size <= self.end - self.offset:
            raise self._invalid_size(size)
        self.offset += size

    def sub(self, size: int) -> "ByteReader":
        """Consume the next ``size`` bytes and return a reader confined to them."""
        start = self.offset
        self.skip(size)
        reader = ByteReader.__new__(ByteReader)
        reader.data, reader.base, reader.offset, reader.end = self.data, self.base, start, start + size
        return reader

    def read_all(self) -> bytes:
        """Consume and return every remaining byte, up to ``end``."""
        return self.read(self.end - self.offset)

    def unpack(self, fmt: struct.Struct) -> tuple[Any, ...]:
        """Consume ``fmt.size`` bytes and return all the values ``fmt`` unpacks from them."""
        offset = self.offset
        if fmt.size > self.end - offset:
            raise self._invalid_size(fmt.size)
        self.offset = offset + fmt.size
        return fmt.unpack_from(self.data, offset)

    def unpack_one(self, fmt: struct.Struct) -> Any:
        """Consume ``fmt.size`` bytes and return the single value ``fmt`` unpacks from them."""
        offset = self.offset
        if fmt.size > self.end - offset:
            raise self._invalid_size(fmt.size)
        self.offset = offset + fmt.size
        return fmt.unpack_from(self.data, offset)[0]

    def read_cstring(self) -> bytes:
        """Read up to (and consume) a NUL terminator; the terminator is not returned."""
        end = self.data.find(b"\0", self.offset, self.end)
        if end == -1:
            raise TruncatedDataError("unterminated C string", offset=self.absolute)
        result = self.data[self.offset : end]
        self.offset = end + 1
        return result
```

#### remaining

```
remaining: int
```

The number of bytes left before `end`.

#### absolute

```
absolute: int
```

The current position as an absolute offset in the outermost buffer.

#### read

```
read(size: int) -> bytes
```

Consume and return the next `size` bytes.

Source code in `bytestruct/__init__.py`

```
def read(self, size: int) -> bytes:
    """Consume and return the next ``size`` bytes."""
    offset = self.offset
    if not 0 <= size <= self.end - offset:
        raise self._invalid_size(size)
    self.offset = offset + size
    return self.data[offset : offset + size]
```

#### skip

```
skip(size: int) -> None
```

Consume the next `size` bytes without returning them.

Source code in `bytestruct/__init__.py`

```
def skip(self, size: int) -> None:
    """Consume the next ``size`` bytes without returning them."""
    if not 0 <= size <= self.end - self.offset:
        raise self._invalid_size(size)
    self.offset += size
```

#### sub

```
sub(size: int) -> ByteReader
```

Consume the next `size` bytes and return a reader confined to them.

Source code in `bytestruct/__init__.py`

```
def sub(self, size: int) -> "ByteReader":
    """Consume the next ``size`` bytes and return a reader confined to them."""
    start = self.offset
    self.skip(size)
    reader = ByteReader.__new__(ByteReader)
    reader.data, reader.base, reader.offset, reader.end = self.data, self.base, start, start + size
    return reader
```

#### read_all

```
read_all() -> bytes
```

Consume and return every remaining byte, up to `end`.

Source code in `bytestruct/__init__.py`

```
def read_all(self) -> bytes:
    """Consume and return every remaining byte, up to ``end``."""
    return self.read(self.end - self.offset)
```

#### unpack

```
unpack(fmt: Struct) -> tuple[Any, ...]
```

Consume `fmt.size` bytes and return all the values `fmt` unpacks from them.

Source code in `bytestruct/__init__.py`

```
def unpack(self, fmt: struct.Struct) -> tuple[Any, ...]:
    """Consume ``fmt.size`` bytes and return all the values ``fmt`` unpacks from them."""
    offset = self.offset
    if fmt.size > self.end - offset:
        raise self._invalid_size(fmt.size)
    self.offset = offset + fmt.size
    return fmt.unpack_from(self.data, offset)
```

#### unpack_one

```
unpack_one(fmt: Struct) -> Any
```

Consume `fmt.size` bytes and return the single value `fmt` unpacks from them.

Source code in `bytestruct/__init__.py`

```
def unpack_one(self, fmt: struct.Struct) -> Any:
    """Consume ``fmt.size`` bytes and return the single value ``fmt`` unpacks from them."""
    offset = self.offset
    if fmt.size > self.end - offset:
        raise self._invalid_size(fmt.size)
    self.offset = offset + fmt.size
    return fmt.unpack_from(self.data, offset)[0]
```

#### read_cstring

```
read_cstring() -> bytes
```

Read up to (and consume) a NUL terminator; the terminator is not returned.

Source code in `bytestruct/__init__.py`

```
def read_cstring(self) -> bytes:
    """Read up to (and consume) a NUL terminator; the terminator is not returned."""
    end = self.data.find(b"\0", self.offset, self.end)
    if end == -1:
        raise TruncatedDataError("unterminated C string", offset=self.absolute)
    result = self.data[self.offset : end]
    self.offset = end + 1
    return result
```

### bytestruct.BytesLike

```
BytesLike = Union[bytes, bytearray, memoryview]
```

Any buffer the parsers accept: `bytes`, `bytearray` or `memoryview`.
