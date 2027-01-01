import struct

from ..errors import FormatError

LARGEST_F32 = float.fromhex('0x1.fffffep+127')
NUMBER_LIMITS = {
    'B': (0, 255),
    'b': (-128, 127),
    'H': (0, 65535),
    'h': (-32768, 32767),
    'I': (0, 4294967295),
    'f': (-LARGEST_F32, LARGEST_F32),
}
STRUCT_CODES_BY_ENCODING = {'u8': 'B', 'i8': 'b', 'u16': 'H', 'i16': 'h', 'u32': 'I', 'f32': 'f'}


class BinaryReader:
    reading = True

    def __init__(self, data):
        self.data = data
        self.byte_offset = 0

    def read_exact_bytes(self, byte_count):
        if self.byte_offset + byte_count > len(self.data):
            raise FormatError('file_ends', file_size_in_bytes=len(self.data), requested_bytes=byte_count)
        chunk = self.data[self.byte_offset : self.byte_offset + byte_count]
        self.byte_offset += byte_count
        return chunk

    def read_number(self, struct_format, entry):
        return struct.unpack('<' + struct_format, self.read_exact_bytes(struct.calcsize(struct_format)))[0]

    def read_count(self, struct_format, entry):
        return self.read_number(struct_format, entry)

    def read_flag(self, entry):
        return self.read_number('B', entry)

    def read_bytes(self, byte_count, entry):
        return list(self.read_exact_bytes(byte_count))

    def read_text(self, entry):
        end = self.data.find(b'\0', self.byte_offset)
        if end < 0:
            raise FormatError('text_unended', offset=self.byte_offset)
        return self.read_exact_bytes(end - self.byte_offset + 1)[:-1].decode('latin-1')

    def process_constant(self, value, entry):
        actual_byte = self.read_exact_bytes(1)[0]
        if actual_byte != value:
            raise FormatError(
                'const_differs',
                const=entry.get('name'),
                found=actual_byte,
                offset=self.byte_offset - 1,
                expected=value,
            )

    def read_object_version(self, object_type, tag):
        actual_bytes = self.read_exact_bytes(2)
        if actual_bytes[0] != tag:
            raise FormatError(
                'wrong_tag',
                object=object_type,
                found=actual_bytes[0],
                offset=self.byte_offset - 2,
                expected=tag,
            )
        return chr(actual_bytes[1])

    def read_effect_version(self, effect):
        return chr(self.read_exact_bytes(1)[0])

    def get_offset(self):
        return self.byte_offset

    def finish(self):
        if self.byte_offset != len(self.data):
            raise FormatError('bytes_left', count=len(self.data) - self.byte_offset, offset=self.byte_offset)


class BinaryWriter:
    reading = False

    def __init__(self):
        self.encoded_bytes = bytearray()

    def write_number(self, struct_format, value, entry):
        minimum, maximum = NUMBER_LIMITS[struct_format]
        if struct_format != 'f' and not isinstance(value, int):
            raise FormatError('not_whole_number', field=entry.get('key'), value=value)
        if not minimum <= value <= maximum:
            raise FormatError(
                'value_does_not_fit', field=entry.get('key'), value=value, range={'from': minimum, 'to': maximum}
            )
        self.encoded_bytes += struct.pack('<' + struct_format, value)

    def write_count(self, struct_format, value, entry):
        self.write_number(struct_format, value, entry)

    def write_flag(self, value, entry):
        self.encoded_bytes.append(value)

    def write_bytes(self, values, entry):
        for byte_value in values:
            self.write_number('B', byte_value, entry)

    def write_text(self, value, entry):
        if '\0' in value:
            raise FormatError('text_has_zero_byte', field=entry.get('key'), index=value.index('\0'))
        try:
            self.encoded_bytes += value.encode('latin-1') + b'\0'
        except UnicodeEncodeError:
            raise FormatError('text_not_latin1', field=entry.get('key'), value=value)

    def process_constant(self, value, entry):
        self.encoded_bytes.append(value)

    def write_object_version(self, object_type, tag, object_version):
        self.encoded_bytes += bytes((tag, ord(object_version)))

    def write_effect_version(self, effect, object_version):
        self.encoded_bytes.append(ord(object_version))

    def get_offset(self):
        return len(self.encoded_bytes)

    def finish(self):
        pass


class ObjectVisitor(BinaryWriter):
    def __init__(self, visit):
        super().__init__()
        self.visit = visit
