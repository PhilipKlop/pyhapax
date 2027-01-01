import struct

from ...definitions.catalog import (
    get_table,
    is_integer,
)
from ..errors import FormatError
from .streams import STRUCT_CODES_BY_ENCODING


def list_unnamed_bits(struct_format, named_bit_mask):
    return [bit for bit in range(8 * struct.calcsize(struct_format)) if not named_bit_mask >> bit & 1]


def split_joined_codes(codec, joins, project_object):
    codes_by_key = {}
    for field_definition in joins:
        joined_field_key, pairs = (
            field_definition['joined']['key'],
            get_table(codec.format_definition, field_definition['joined']['names']),
        )
        codec.register_known_fields(project_object, field_definition['key'])
        value = project_object.get(field_definition['key'])
        if joined_field_key not in project_object and isinstance(value, str) and value in pairs:
            codes_by_key[field_definition['key']], codes_by_key[joined_field_key] = pairs[value]
    return codes_by_key


def join_field_codes(codec, joins, project_object):
    codes = codec.field_codes_by_object_id.get(id(project_object), {})
    for field_definition in joins:
        joined_field_key = field_definition['joined']['key']
        pair = [codes[field_definition['key']][0], codes[joined_field_key][0]]
        name = next(
            (
                joined_name
                for joined_name, codes in get_table(
                    codec.format_definition, field_definition['joined']['names']
                ).items()
                if codes == pair
            ),
            None,
        )
        if name is not None:
            project_object[field_definition['key']] = name
            del project_object[joined_field_key]


def process_bit_fields(codec, field_definition, project_object):
    struct_format, named_bit_mask = (
        STRUCT_CODES_BY_ENCODING[field_definition['encoding']],
        sum(
            1 << bit_definition['bit']
            for bit_definition in field_definition['bits']
            if 'bit' in bit_definition
        ),
    )
    if codec.io.reading:
        codec.path.append(field_definition['bits_of'])
        stored = codec.io.read_number(struct_format, field_definition)
        codec.path.pop()
        for bit_definition in field_definition['bits']:
            codec.set_field_value(
                bit_definition,
                project_object,
                stored >> bit_definition['bit'] & 1 if 'bit' in bit_definition else stored & ~named_bit_mask,
            )
        return
    stored = 0
    for bit_definition in field_definition['bits']:
        field_value = codec.get_field_value(bit_definition, project_object)
        if not is_integer(field_value):
            raise FormatError('not_whole_number', field=bit_definition['key'], value=field_value)
        if 'bit' in bit_definition:
            if field_value not in (0, 1):
                raise FormatError(
                    'value_does_not_fit',
                    field=bit_definition['key'],
                    value=field_value,
                    range={'from': 0, 'to': 1},
                )
        else:
            unnamed_bits = list_unnamed_bits(struct_format, named_bit_mask)
            if field_value < 0 or field_value & ~sum(1 << bit for bit in unnamed_bits):
                raise FormatError('wrong_bits', field=bit_definition['key'], value=field_value, bits=unnamed_bits)
        stored |= field_value << bit_definition.get('bit', 0)
    codec.path.append(field_definition['bits_of'])
    codec.io.write_number(struct_format, stored, field_definition)
    codec.path.pop()


def process_flagged_list(codec, field_definition, field_value, project_object):
    flag, stored_entry = (
        field_definition['flag_list'],
        {field_key: item for field_key, item in field_definition.items() if field_key != 'flag_list'},
    )
    mask = 1 << flag['bit']
    if codec.io.reading:
        stored = codec.io.read_bytes(field_definition['length'], field_definition)
        project_object[field_definition['key']], project_object[flag['key']] = (
            [byte_value & ~mask for byte_value in stored],
            [byte_value >> flag['bit'] & 1 for byte_value in stored],
        )
        return project_object[field_definition['key']]
    flags = codec.get_field_value(flag, project_object)
    for field, values, maximum in (
        (field_definition['key'], field_value, mask - 1),
        (flag['key'], flags, 1),
    ):
        if not isinstance(values, list) or len(values) != field_definition['length']:
            raise FormatError('not_byte_list', field=field, length=field_definition['length'], value=values)
        for item in values:
            if not is_integer(item):
                raise FormatError('not_whole_number', field=field, value=item)
            if not 0 <= item <= maximum:
                raise FormatError('value_does_not_fit', field=field, value=item, range={'from': 0, 'to': maximum})
    codec.process_encoded_value(
        stored_entry, [item | on << flag['bit'] for item, on in zip(field_value, flags)]
    )
    return field_value
