import math

from ...definitions.catalog import (
    STORED_CODE_KEY,
    find_code_for_name,
    get_name_for_code,
    get_stored_code,
    get_table,
    has_code_name,
    is_integer,
    is_number,
    is_stored_code,
    list_names,
    rejects_unnamed_code,
)
from ..errors import FormatError
from .streams import NUMBER_LIMITS, STRUCT_CODES_BY_ENCODING


def decode_field_value(code, field_definition, names):
    if names is not None and has_code_name(code, names):
        return get_name_for_code(code, names)
    if 'divisor' in field_definition:
        return code / field_definition['divisor']
    if 'multiplier' in field_definition:
        return code * field_definition['multiplier']
    value = (
        code + field_definition['display_offset']
        if 'display_offset' in field_definition and code >= 0
        else code
    )
    return {STORED_CODE_KEY: code} if names is not None and value in list_names(names) else value


def encode_field_value(field_value, field_definition, names):
    key = field_definition.get('key')
    if isinstance(field_value, float) and not math.isfinite(field_value):
        raise FormatError('not_a_number' if math.isnan(field_value) else 'too_large', field=key, value=field_value)
    if 'divisor' in field_definition or 'multiplier' in field_definition:
        if not is_number(field_value):
            raise FormatError('not_a_number', field=key, value=field_value)
        if 'multiplier' in field_definition:
            return field_value / field_definition['multiplier']
        scaled = field_value * field_definition['divisor']
        if isinstance(scaled, float) and not math.isfinite(scaled):
            raise FormatError('too_large', field=key, value=field_value)
        code = round(scaled)
        if abs(code - scaled) > 1e-6:
            raise FormatError(
                'not_whole_division', field=key, value=field_value, divisor=field_definition['divisor']
            )
        return code
    if names is not None:
        code = get_stored_code(field_value, names)
        if is_stored_code(field_value) and not is_integer(code):
            raise FormatError('not_whole_code', field=key, value=field_value)
        if code is None and field_value is not None:
            raise FormatError('not_a_name', field=key, value=field_value, names=list_names(names))
        if code is not field_value:
            return code
    if not is_number(field_value):
        raise FormatError('not_name_or_number', field=key, value=field_value)
    if 'display_offset' in field_definition:
        if not is_integer(field_value):
            raise FormatError('not_whole_number', field=key, value=field_value)
        if field_value >= field_definition['display_offset']:
            return field_value - field_definition['display_offset']
        if field_value >= 0:
            raise FormatError(
                'below_display_offset',
                field=key,
                value=field_value,
                display_offset=field_definition['display_offset'],
            )
    return field_value


def process_number(codec, field_definition, field_value):
    struct_format = STRUCT_CODES_BY_ENCODING[field_definition['encoding']]
    names = codec.resolve_names(field_definition.get('names'))
    if codec.io.reading:
        code = codec.io.read_number(struct_format, field_definition)
        value = decode_field_value(code, field_definition, names)
    else:
        code = encode_field_value(field_value, field_definition, names)
        value = field_value
    refuse = field_definition.get('unnamed_code_rejection')
    if (
        refuse
        and (codec.io.reading is False or refuse.get('on') != 'encode')
        and rejects_unnamed_code(field_definition, code, names)
    ):
        reject_unnamed_code(codec, refuse, code, names)
    if not codec.io.reading:
        check_encoding_limits(struct_format, field_definition, field_value, code, names)
        codec.io.write_number(struct_format, code, field_definition)
    return value, code, names


def check_encoding_limits(struct_format, field_definition, field_value, code, names):
    minimum, maximum = NUMBER_LIMITS[struct_format]
    if not is_number(code) or minimum <= code <= maximum:
        return
    if names is None:
        minimum, maximum = (decode_field_value(limit, field_definition, None) for limit in (minimum, maximum))
    raise FormatError(
        'value_does_not_fit',
        field=field_definition.get('key'),
        value=field_value,
        range={'from': minimum, 'to': maximum},
    )


def reject_unnamed_code(codec, refuse, code, names):
    object_type, object_version, _ = codec.get_current_object()
    values = {'value': code, 'object': object_type, 'version': object_version}
    if 'from' in refuse:
        values['names'] = [
            get_name_for_code(candidate_code, names)
            for candidate_code in sorted(map(int, names))
            if candidate_code >= refuse['from']
        ]
    raise FormatError(refuse['refusal'], **values)


def get_panel_pitch(format_definition, entry, value):
    if entry.get('names') == 'PANEL_NOTE_NAMES' and isinstance(value, str):
        index = find_code_for_name(value, get_table(format_definition, 'JSON_NOTE_NAMES'))
        if index is not None:
            return get_table(format_definition, 'PANEL_NOTE_NAMES')[index]
    return value
