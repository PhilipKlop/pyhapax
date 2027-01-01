from ...definitions.catalog import (
    find_code_for_name,
    get_name_for_code,
    get_table,
    is_integer,
    list_names,
)
from ...definitions.destinations import (
    DESTINATION_BYTE_KEYS,
    DESTINATION_BYTE_OFFSETS,
    decode_destination_parts,
)
from ..errors import FormatError
from .numbers import get_panel_pitch


def process_destination(codec, field_definition, field_value):
    type_names = codec.resolve_names(field_definition['names'])
    if codec.io.reading:
        data = codec.io.read_bytes(8, field_definition)
        destination_type = get_name_for_code(int.from_bytes(bytes(data[:4]), 'little'), type_names)
        destination = {
            'type': destination_type,
            **decode_destination_parts(codec.format_definition, destination_type, data[4], data[5]),
        }
        if data[6] or data[7]:
            destination['bytes_6_7'] = bytes(data[6:8]).hex()
        return destination
    codec.io.write_bytes(
        encode_destination(codec.format_definition, field_value, type_names), field_definition
    )
    return field_value


def list_destination_fields(format_definition, destination):
    parts = (
        format_definition['objects']['id_parts'].get(destination['type'], [])
        if isinstance(destination['type'], str)
        else []
    )
    defined_byte_offsets = {part['byte'] for part in parts}
    if parts and all(key in destination for key in DESTINATION_BYTE_KEYS):
        return ['type', *DESTINATION_BYTE_KEYS, 'bytes_6_7']
    return (
        ['type']
        + [part['key'] for part in parts]
        + [
            key
            for byte_offset, key in zip(DESTINATION_BYTE_OFFSETS, DESTINATION_BYTE_KEYS)
            if byte_offset not in defined_byte_offsets
        ]
        + ['bytes_6_7']
    )


def encode_destination_parts(format_definition, destination):
    parts = format_definition['objects']['id_parts'].get(destination.get('type'), [])
    data = {
        byte_offset: destination.get(key, 0)
        for byte_offset, key in zip(DESTINATION_BYTE_OFFSETS, DESTINATION_BYTE_KEYS)
    }
    if parts and not all(key in destination for key in DESTINATION_BYTE_KEYS):
        data.update({part['byte']: 0 for part in parts})
        for part in parts:
            key, names = part['key'], get_table(format_definition, part.get('names'))
            if key not in destination:
                raise FormatError('field_missing', field=key)
            code = (
                find_code_for_name(get_panel_pitch(format_definition, part, destination[key]), names)
                if names is not None
                else destination[key]
            )
            if code is None and names is not None:
                raise FormatError('not_a_name', field=key, value=destination[key], names=list_names(names))
            if names is None and is_integer(code):
                code -= part.get('display_offset', 0)
            min_code, max_code = part.get('from', 0), part.get('to', (1 << part.get('width', 8)) - 1)
            if not is_integer(code):
                raise FormatError('not_whole_number', field=key, value=destination[key])
            if not min_code <= code <= max_code:
                display_offset = part.get('display_offset', 0)
                raise FormatError(
                    'value_does_not_fit',
                    field=key,
                    value=destination[key],
                    range={'from': min_code + display_offset, 'to': max_code + display_offset},
                )
            data[part['byte']] |= code << part.get('shift', 0)
    for key, value in zip(DESTINATION_BYTE_KEYS, data.values()):
        if not is_integer(value) or not 0 <= value <= 255:
            raise FormatError('value_does_not_fit', field=key, value=value, range={'from': 0, 'to': 255})
    return list(data.values())


def encode_destination(format_definition, destination, type_names):
    if not isinstance(destination, dict) or 'type' not in destination:
        raise FormatError('id_without_type', value=destination)
    known_keys = list_destination_fields(format_definition, destination)
    for key in destination:
        if key not in known_keys:
            raise FormatError('unknown_field', field=key, known=known_keys)
    data = bytearray(8)
    code = (
        destination['type']
        if is_integer(destination['type'])
        else find_code_for_name(destination['type'], type_names)
    )
    if code is None:
        raise FormatError('not_a_name', field='type', value=destination['type'], names=list_names(type_names))
    data[:4] = code.to_bytes(4, 'little')
    data[4:6] = encode_destination_parts(format_definition, destination)
    if 'bytes_6_7' in destination:
        data[6:8] = bytes.fromhex(destination['bytes_6_7'])
    return list(data)
