from .catalog import get_name_for_code, get_table, has_code_name

DESTINATION_BYTE_OFFSETS = (4, 5)


DESTINATION_BYTE_KEYS = tuple('byte_%d' % byte_offset for byte_offset in DESTINATION_BYTE_OFFSETS)


def decode_destination_parts(format_definition, destination_type, *stored):
    data, parts = (
        dict(zip(DESTINATION_BYTE_OFFSETS, stored)),
        format_definition['objects']['id_parts'].get(destination_type, []),
    )
    destination_parts = {}
    for part in parts:
        code = data[part['byte']] >> part.get('shift', 0) & (1 << part.get('width', 8)) - 1
        names = get_table(format_definition, part.get('names'))
        if (
            not has_code_name(code, names)
            if names is not None
            else not part.get('from', 0) <= code <= part.get('to', code)
        ):
            return dict(zip(DESTINATION_BYTE_KEYS, stored))
        destination_parts[part['key']] = (
            code + part.get('display_offset', 0) if names is None else get_name_for_code(code, names)
        )
    defined_byte_offsets = {part['byte'] for part in parts}
    destination_parts.update(
        {
            key: data[byte_offset]
            for byte_offset, key in zip(DESTINATION_BYTE_OFFSETS, DESTINATION_BYTE_KEYS)
            if byte_offset not in defined_byte_offsets and data[byte_offset]
        }
    )
    return destination_parts
