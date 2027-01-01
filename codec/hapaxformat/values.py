import re
import struct
from ..errors import FormatError
from ...definitions.catalog import (
    find_field_definition,
    is_number,
    is_integer,
    get_latest_object_version,
    get_latest_firmware_release,
    list_names,
    get_name_for_code,
    has_code_name,
    iter_nested_entries,
    get_release_table,
    get_table,
    get_type_entries,
)
from .destinations import encode_destination_parts, decode_destination_parts
from .fields import (
    RangeContext,
    get_destination_track,
    resolve_destination_effect,
    find_effect_slot,
    resolve_effect_parameter,
    get_effect_table_entry,
    is_in_range,
    get_panel_range,
    resolve_field_range,
    resolve_shown_range,
    split_value_parts,
    get_storable_range,
)


def get_field_names(format_definition, owner, field_definition):
    names = field_definition.get('names') if field_definition else None
    if isinstance(names, dict) and 'release' in names:
        return (
            get_release_table(
                format_definition, owner, get_latest_object_version(format_definition, owner), names['release']
            )
            if owner in format_definition['objects']['objects']
            else get_table(format_definition, names['release'])
        )
    return get_table(format_definition, names) if isinstance(names, str) else names


def resolve_effect_quantity(format_definition, quantity_name, context):
    release_definition, effect, parameter_offset = resolve_effect_parameter(format_definition, context)
    return get_effect_table_entry(
        release_definition, quantity_name, effect, parameter_offset
    )


def select_display_format(format_definition, value_format, context):
    while isinstance(value_format, dict) and value_format.get('type') in ('by_destination', 'effect'):
        destination = (context or {}).get('destination') or {}
        if value_format['type'] == 'by_destination':
            value_format = value_format['formats'].get(destination.get('type'))
            continue
        effect, parameter_offset = resolve_destination_effect(
            get_destination_track(context or {}, destination), dict(destination, type='FX')
        )
        formats = (
            format_definition['releases'][get_latest_firmware_release(format_definition)]
            .get('effect_parameter_formats', {})
            .get(effect)
        )
        value_format = (
            formats[parameter_offset]
            if formats and parameter_offset is not None and parameter_offset < len(formats)
            else None
        )
    return value_format


def get_field_format(format_definition, owner, path, context):
    context = context or {}
    path = tuple(path)
    if owner == 'parameter' and path == ('value',):
        release_definition, effect, parameter_offset = resolve_effect_parameter(format_definition, context)
        return (
            get_effect_table_entry(release_definition, 'effect_parameter_formats', effect, parameter_offset),
            release_definition['effect_parameter_panel_ranges'][effect][parameter_offset],
            get_effect_table_entry(release_definition, 'effect_parameter_storable_ranges', effect, parameter_offset),
            None,
        )
    field_definition = find_field_definition(format_definition, owner, path)
    if field_definition is None and path == ('port',):
        field_definition = next(
            (
                entry
                for entry in iter_nested_entries(get_type_entries(format_definition, owner))
                if entry.get('encoding') == 'port'
            ),
            None,
        )
    if field_definition is None:
        return None, None, None, None
    inner = (
        field_definition.get('optional')
        if isinstance(field_definition.get('optional'), dict)
        else field_definition
    )
    return (
        select_display_format(format_definition, field_definition.get('format'), context),
        get_panel_range(field_definition, get_latest_firmware_release(format_definition)),
        get_storable_range(field_definition, get_latest_firmware_release(format_definition)),
        get_field_names(format_definition, owner, inner),
    )


def format_field_label(owner, path):
    return '.'.join([owner] + [str(path_component) for path_component in path])


def build_range_context(format_definition, owner, path, names, context):
    context = context or {}
    entry = find_field_definition(format_definition, owner, tuple(path)) or {}

    def resolve_context_quantity(quantity_name):
        if quantity_name in ('effect_parameter_panel_ranges', 'effect_parameter_storable_ranges'):
            return resolve_effect_quantity(format_definition, quantity_name, context)
        return context.get(quantity_name, context.get('quantities', {}).get(quantity_name))

    return RangeContext(
        format_definition,
        get_latest_firmware_release(format_definition),
        entry,
        names,
        None,
        [],
        context.get('position'),
        resolve_context_quantity,
    )


def resolve_nested_range(range_definition, range_context):
    while isinstance(range_definition, dict) and set(range_definition) & {
        'by_effect',
        'by_destination',
        'by_curve',
        'same_as',
    }:
        inner = resolve_field_range(range_definition, range_context)
        if inner is range_definition:
            break
        range_definition = inner
    return range_definition


def list_candidate_values(range_definition, names):
    if not isinstance(range_definition, dict):
        return []
    candidate_values = list(range_definition.get('values', []))
    if range_definition.get('allows_null'):
        candidate_values.append(None)
    if 'codes' in range_definition:
        candidate_values += [
            get_name_for_code(code, names)
            for code in range(range_definition['codes']['from'], range_definition['codes']['to'] + 1)
        ]
    elif range_definition.get('requires_named_code') and names is not None:
        candidate_values += list_names(names)
    elif is_integer(range_definition.get('from')) and is_integer(range_definition.get('to')):
        candidate_values += list(range(range_definition['from'], range_definition['to'] + 1))
    return candidate_values


def normalize_text(text):
    return ' '.join(str(text).upper().split())


def format_number(value_format, value):
    if not is_number(value):
        return None if value is None else str(value)
    shown = (
        (value - value_format.get('centre', 0))
        * value_format.get('scale_factor', 1)
        / value_format.get('scale_divisor', 1)
    )
    decimals = value_format.get('decimals', 0)
    magnitude = '%.*f' % (decimals, abs(shown))
    if 'digits' in value_format:
        whole, decimal_point, fraction = magnitude.partition('.')
        magnitude = whole.zfill(value_format['digits']) + decimal_point + fraction
    sign = '-' if shown < 0 and float(magnitude) else ('+' if value_format.get('plus') and shown > 0 else '')
    text = sign + magnitude
    if 'width' in value_format:
        text = text[: value_format['width']]
    return value_format.get('prefix', '') + text + value_format.get('unit', '')


def extract_numeric_text(value_format, text):
    for part in ('prefix', 'unit'):
        piece = normalize_text(value_format.get(part, ''))
        if piece and part == 'prefix' and text.startswith(piece):
            text = text[len(piece) :].strip()
        if piece and part == 'unit' and text.endswith(piece):
            text = text[: -len(piece)].strip()
    try:
        return float(text)
    except ValueError:
        return None


def parse_text_key(key):
    if key == 'null':
        return None
    try:
        return int(key)
    except ValueError:
        try:
            return float(key)
        except ValueError:
            return key


def parse_number(value_format, text):
    for key, shown in value_format.get('texts', {}).items():
        if normalize_text(shown) == text:
            return parse_text_key(key)
    for part in ('prefix', 'unit'):
        piece = normalize_text(value_format.get(part, ''))
        if piece and part == 'prefix' and text.startswith(piece):
            text = text[len(piece) :].strip()
        if piece and part == 'unit' and text.endswith(piece):
            text = text[: -len(piece)].strip()
    try:
        shown = float(text)
    except ValueError:
        return UNRECOGNIZED_VALUE
    value = shown * value_format.get('scale_divisor', 1) / value_format.get(
        'scale_factor', 1
    ) + value_format.get('centre', 0)
    decimals = value_format.get('decimals', 0)
    if abs(value * 10**decimals - round(value * 10**decimals)) > 1e-6:
        return UNRECOGNIZED_VALUE
    return round(value, decimals) if decimals else int(round(value))


def format_destination(format_definition, value, context):
    if not isinstance(value, dict):
        return None
    destination_type, (first_byte, second_byte) = (
        value.get('type'),
        encode_destination_parts(format_definition, value),
    )
    fixed = {
        'AFTERTOUCH': 'AFTERTOUCH',
        'PITCHBEND': 'PITCHBEND',
        'PC': 'PC',
        'VELOCITY': 'VELOCITY',
        'KEYTRACKING': 'KEYTRACKING',
        'FILL': 'FILL',
    }
    if destination_type in fixed:
        return fixed[destination_type]
    if destination_type == 'CC':
        return (
            get_table(format_definition, 'CC_NAMES')[second_byte] if second_byte < 120 else 'CC%d' % second_byte
        )
    if destination_type == 'CV IN':
        return 'CV IN 1' if first_byte % 2 else 'CV IN 2'
    if destination_type == 'LFO':
        return 'LFO A' if first_byte % 2 else 'LFO B'
    if destination_type == 'CV OUT':
        return 'CV%d' % first_byte
    if destination_type == 'POLY AFTERTOUCH':
        return 'P AFTERTOUCH K%d' % first_byte
    if destination_type == 'VOID':
        return 'VOID > %d' % (first_byte + 1)
    if destination_type == 'NRPN':
        return '0x%02X 0x%02X (%d)' % (value['msb'], value['lsb'], value['msb'] * 128 + value['lsb'])
    if destination_type == 'CC PAIR':
        return 'CC%d + CC%d' % (first_byte, second_byte)
    if destination_type == 'FX':
        slot, effect = find_effect_slot(get_destination_track(context or {}, value), first_byte >> 5)
        if effect is None or slot > 7:
            return 'ERROR_NULL_FX'
        name = next(
            (
                parameter.get('name')
                for parameter in effect.get('parameters', [])
                if parameter.get('index') == second_byte
            ),
            None,
        )
        return 'FX %d %s %s' % (slot, effect['type'], name)
    return None


DESTINATION_PATTERNS = (
    (r'CV IN ([12])', 'CV IN', lambda match: (int(match[1] == '1'), 0)),
    (r'LFO ([AB])', 'LFO', lambda match: (int(match[1] == 'A'), 0)),
    (r'CV(\d+)', 'CV OUT', lambda match: (int(match[1]), 0)),
    (r'P AFTERTOUCH K(\d+)', 'POLY AFTERTOUCH', lambda match: (int(match[1]), 0)),
    (r'VOID > (\d+)', 'VOID', lambda match: (int(match[1]) - 1, 0)),
    (
        r'0X([0-9A-F]{2}) 0X([0-9A-F]{2}) \((\d+)\)',
        'NRPN',
        lambda match: (int(match[1], 16) << 1, int(match[2], 16)),
    ),
    (r'CC(\d+) \+ CC(\d+)', 'CC PAIR', lambda match: (int(match[1]), int(match[2]))),
    (r'CC(\d+)( .*)?', 'CC', lambda match: (0, int(match[1]))),
)


def parse_destination(format_definition, text, context):
    for name in ('AFTERTOUCH', 'PITCHBEND', 'PC', 'VELOCITY', 'KEYTRACKING', 'FILL'):
        if text == name:
            return {'type': name}
    match = re.fullmatch(r'FX (\d+) (\S+) (.+)', text)
    if match:
        slots = (((context or {}).get('track') or {}).get('effects') or {}).get('slots') or {}
        effect = slots.get(match[1]) if isinstance(slots, dict) else None
        parameter = next(
            (
                candidate_parameter
                for candidate_parameter in (effect or {}).get('parameters', [])
                if normalize_text(candidate_parameter.get('name')) == match[3]
            ),
            None,
        )
        if not effect or effect['type'] != match[2] or parameter is None:
            return UNRECOGNIZED_VALUE
        track = (context or {}).get('track', {}).get('number', 0)
        return {
            'type': 'FX',
            'effect_id': effect['effect_id'],
            'track': track,
            'project': get_table(format_definition, 'PROJECT_SLOTS')[0],
            'parameter_index': parameter['index'],
        }
    for pattern, destination_type, stored in DESTINATION_PATTERNS:
        match = re.fullmatch(pattern, text)
        if match:
            data = stored(match)
            return (
                {
                    'type': destination_type,
                    **decode_destination_parts(format_definition, destination_type, *data),
                }
                if all(0 <= byte_value <= 255 for byte_value in data)
                else UNRECOGNIZED_VALUE
            )
    return UNRECOGNIZED_VALUE


def format_port(value_format, value):
    if isinstance(value, str):
        return value
    if not isinstance(value, dict):
        return None
    port = value.get('port')
    if port in value_format.get('lines', {}):
        return '%s %s' % (port, value_format['lines'][port])
    usb = {'USB DEVICE': ('USB DEVICE', 'USB DEV'), 'USB HOST': ('USB HOST', 'USB HOST')}
    if port in usb:
        cable = value.get('cable', 1)
        return usb[port][0] if cable == 1 else '%s %d' % (usb[port][1], cable)
    return None


def parse_port(value_format, text, names):
    for key, shown in value_format.get('texts', {}).items():
        if normalize_text(shown) == text:
            return key
    for port, line in value_format.get('lines', {}).items():
        if text in (port, normalize_text('%s %s' % (port, line))):
            return {'port': port}
    match = re.fullmatch(r'USB (DEVICE|DEV|HOST)(?: (\d+))?', text)
    numbered = match and match[2] is not None and int(match[2]) > 1
    if match and (numbered if match[1] == 'DEV' else match[2] is None or (match[1] == 'HOST' and numbered)):
        port = 'USB HOST' if match[1] == 'HOST' else 'USB DEVICE'
        return {'port': port, 'cable': int(match[2] or 1)}
    named_values = [port_name for port_name in list_names(names) if isinstance(port_name, str)] if names else []
    return next(
        (port_name for port_name in named_values if normalize_text(port_name) == text), UNRECOGNIZED_VALUE
    )


def calculate_sixteenth_notes_per_bar(context):
    numerator, denominator = (context or {}).get('time_signature', '4/4').split('/')
    return int(numerator) * 16 // int(denominator)


def format_bars(value_format, value, context):
    if not is_integer(value):
        return None
    sixteenths_per_bar = calculate_sixteenth_notes_per_bar(context)
    whole_bars, remaining_sixteenths = divmod(value, sixteenths_per_bar)
    if whole_bars == 0:
        return str(value)
    if remaining_sixteenths:
        return '%d %d:%d' % (value, whole_bars, remaining_sixteenths)
    return '%d %s' % (value, value_format['one'] if whole_bars == 1 else '%d BARS' % whole_bars)


def format_power(value_format, value):
    if not is_number(value):
        return None
    shown = '%.*f' % (
        value_format['decimals'],
        value_format['from'] * (value_format['to'] / value_format['from']) ** (value / value_format['steps']),
    )
    whole, _, fraction = shown.partition('.')
    return whole if not fraction.strip('0') else shown


def format_sixteenth_notes(format_definition, value):
    ticks_per_sixteenth_note = format_definition['files']['units']['ticks_per_sixteenth_note']
    if not is_integer(value) or value < 1:
        return None
    if value >= ticks_per_sixteenth_note:
        return '%d%s' % (value // ticks_per_sixteenth_note, '+' if value % ticks_per_sixteenth_note else '')
    return '1/%d%s' % (-(-ticks_per_sixteenth_note // value), '+' if ticks_per_sixteenth_note % value else '')


def format_sixteenth_note_percentage(format_definition, value):
    shown = int(abs(value) * 100 / format_definition['files']['units']['ticks_per_sixteenth_note'])
    return '%s%d%%' % ('-' if value < 0 else '+' if value > 0 else '', shown)


UNRECOGNIZED_VALUE = object()


def get_text_key(value):
    return 'null' if value is None else str(value)


def get_format_table(format_definition, names):
    if isinstance(names, dict):
        release_definition = format_definition['releases'][get_latest_firmware_release(format_definition)]
        return release_definition.get('tables', {}).get(
            names['release'], get_table(format_definition, names['release'])
        )
    return get_table(format_definition, names)


def format_value_text(format_definition, value_format, value, names, context=None):
    format_type = value_format['type']
    if get_text_key(value) in value_format.get('texts', {}):
        return value_format['texts'][get_text_key(value)]
    if format_type == 'number':
        return format_number(value_format, value)
    if format_type == 'switch':
        return value_format.get('on', 'ON') if value else value_format.get('off', 'OFF')
    if format_type == 'text':
        return '' if value is None else str(value)
    if format_type == 'name':
        return '' if value is None else str(value)
    if format_type == 'names':
        shown = get_format_table(format_definition, value_format['names'])
        code = value - value_format.get('first', 0) if is_integer(value) else None
        return (
            get_name_for_code(code, shown)
            if code is not None and has_code_name(code, shown)
            else format_number({}, value)
        )
    if format_type == 'power':
        return format_power(value_format, value)
    if format_type == 'ranges':
        return next((text for upper_bound, text in value_format['ranges'] if is_number(value) and value <= upper_bound), None)
    if format_type == 'bars':
        return format_bars(value_format, value, context)
    if format_type == 'destination':
        return format_destination(format_definition, value, context)
    if format_type == 'port':
        return format_port(value_format, value)
    if format_type == 'sixteenth_notes':
        return format_sixteenth_notes(format_definition, value)
    if format_type == 'sixteenth_note_percent':
        return format_sixteenth_note_percentage(format_definition, value)
    raise FormatError('format_type_unknown', type=format_type)


def format_panel_value(format_definition, owner, path, value, context=None):
    value_format, _, _, names = get_field_format(format_definition, owner, path, context)
    if value_format is None:
        raise FormatError('not_shown', field=format_field_label(owner, path))
    text = format_value_text(format_definition, value_format, value, names, context)
    if text is None:
        raise FormatError('value_not_shown', field=format_field_label(owner, path), value=value)
    return text


def parse_panel_value(format_definition, owner, path, text, context=None):
    value_format, range_definition, storable_range, names = get_field_format(
        format_definition, owner, path, context
    )
    label = format_field_label(owner, path)
    if value_format is None:
        raise FormatError('not_shown', field=label)
    range_context = build_range_context(format_definition, owner, path, names, context)
    range_definition = resolve_nested_range(range_definition, range_context)
    normalized_text = normalize_text(text)
    for key, shown_text in value_format.get('texts', {}).items():
        if normalize_text(shown_text) == normalized_text:
            return parse_text_key(key)
    if value_format['type'] == 'number' and 'width' not in value_format:
        value = parse_number(value_format, normalized_text)
    elif value_format['type'] == 'number':
        value = UNRECOGNIZED_VALUE
        for allowed in (range_definition, resolve_nested_range(storable_range, range_context)):
            texts = [
                (
                    candidate_value,
                    format_value_text(format_definition, value_format, candidate_value, names, context),
                )
                for candidate_value in list_candidate_values(allowed, names)
            ]
            value = next(
                (
                    candidate_value
                    for candidate_value, candidate_text in texts
                    if normalize_text(candidate_text) == normalized_text
                ),
                UNRECOGNIZED_VALUE,
            )
            if value is UNRECOGNIZED_VALUE and extract_numeric_text(value_format, normalized_text) is not None:
                value = next(
                    (
                        candidate_value
                        for candidate_value, candidate_text in texts
                        if extract_numeric_text(value_format, normalize_text(candidate_text))
                        == extract_numeric_text(value_format, normalized_text)
                    ),
                    UNRECOGNIZED_VALUE,
                )
            if value is not UNRECOGNIZED_VALUE:
                break
    elif value_format['type'] == 'text':
        value = text if text != '' else None
    elif value_format['type'] == 'destination':
        value = parse_destination(format_definition, normalized_text, context)
    elif value_format['type'] == 'port':
        value = parse_port(value_format, normalized_text, names)
    elif value_format['type'] == 'bars' and normalized_text not in map(
        normalize_text, value_format.get('texts', {}).values()
    ):
        first = normalized_text.split(' ')[0]
        value = int(first) if first.isdigit() else UNRECOGNIZED_VALUE
    else:
        value = UNRECOGNIZED_VALUE
        for allowed in (range_definition, resolve_nested_range(storable_range, range_context)):
            value = next(
                (
                    candidate_value
                    for candidate_value in list_candidate_values(allowed, names)
                    if format_value_text(format_definition, value_format, candidate_value, names, context)
                    is not None
                    and normalize_text(
                        format_value_text(format_definition, value_format, candidate_value, names, context)
                    )
                    == normalized_text
                ),
                UNRECOGNIZED_VALUE,
            )
            if value is not UNRECOGNIZED_VALUE:
                break
    if value is UNRECOGNIZED_VALUE:
        raise FormatError('text_not_shown', field=label, text=text)
    if not is_in_range(range_definition, value, range_context):
        raise FormatError(
            'text_out_of_range', field=label, value=value, range=resolve_shown_range(range_definition, range_context)
        )
    return value


def round_to_float32(number):
    return struct.unpack('<f', struct.pack('<f', number))[0]


def distribute_values(min_value, max_value, count):
    last_index = count - 1
    if max_value <= last_index:
        return [max(index, min_value) for index in range(count)]
    return [
        int(
            round_to_float32(
                round_to_float32(round_to_float32(index) / round_to_float32(last_index))
                * round_to_float32(max_value - min_value)
                + round_to_float32(min_value)
            )
        )
        for index in range(count)
    ]


def find_missing_destination_part(panel_range, context):
    destination = context.get('destination') or {}
    if destination.get('type') not in panel_range['by_destination']:
        return 'type'
    if destination['type'] != 'FX':
        return 'range'
    track = get_destination_track(context, destination)
    _, effect = find_effect_slot(track, destination.get('effect_id'))
    if effect is None:
        return 'effect'
    return 'parameter' if resolve_destination_effect(track, destination)[1] is None else 'range'


def get_absent_value(format_definition, owner, path, context=None):
    path = tuple(path)
    label = format_field_label(owner, path)
    field_definition = find_field_definition(format_definition, owner, path)
    rule = (field_definition or {}).get('absent_value')
    if rule is None:
        raise FormatError('no_absent_value', field=label)
    context = context or {}
    panel_range = get_panel_range(field_definition, get_latest_firmware_release(format_definition))
    range_definition = resolve_nested_range(
        panel_range, build_range_context(format_definition, owner, path, None, context)
    )
    if (
        not isinstance(range_definition, dict)
        or not is_number(range_definition.get('from'))
        or not is_number(range_definition.get('to'))
    ):
        error = FormatError(
            'absent_value_unresolved',
            field=label,
            destination=context.get('destination'),
            missing=find_missing_destination_part(panel_range, context),
        )
        if 'location' in context:
            error.location = dict(context['location'], path=[*context['location']['path'], *path])
        raise error
    return distribute_values(range_definition['from'], range_definition['to'], rule['spread'])


def split_panel_value(format_definition, owner, path, value, context=None):
    path = tuple(path)
    label = format_field_label(owner, path)
    value_format, range_definition, _, names = get_field_format(format_definition, owner, path, context)
    if owner != 'parameter' and find_field_definition(format_definition, owner, path) is not None:
        range_definition = get_panel_range(
            find_field_definition(format_definition, owner, path),
            get_latest_firmware_release(format_definition),
        )
    if isinstance(range_definition, dict) and 'parts' in range_definition:
        pieces = split_value_parts(range_definition, value)
        if pieces is None:
            raise FormatError(
                'value_not_parts', field=label, value=value, joined_by=range_definition['joined_by']
            )
        return {
            'parts': [
                {
                    'name': part['name'],
                    'value': piece,
                    'range': {
                        field_key: field_value for field_key, field_value in part.items() if field_key != 'name'
                    },
                }
                for part, piece in zip(range_definition['parts'], pieces)
            ],
            'joined_by': range_definition['joined_by'],
        }
    if value_format is None or value_format['type'] != 'number':
        raise FormatError('no_parts', field=label)
    if get_text_key(value) in value_format.get('texts', {}):
        return {'text': value_format['texts'][get_text_key(value)]}
    if not is_number(value):
        raise FormatError('value_not_shown', field=label, value=value)
    scale = value_format.get('scale_factor', 1) / value_format.get('scale_divisor', 1)
    centre, decimals = value_format.get('centre', 0), value_format.get('decimals', 0)
    number = round((value - centre) * scale, decimals)
    return {
        'number': int(number) if decimals == 0 else number,
        'prefix': value_format.get('prefix', ''),
        'unit': value_format.get('unit', ''),
        'decimals': decimals,
        'scale': scale,
        'centre': centre,
    }


def combine_panel_value(format_definition, owner, path, parts, context=None):
    if 'text' in parts:
        value_format = get_field_format(format_definition, owner, tuple(path), context)[0]
        return next(
            parse_text_key(field_key)
            for field_key, text in value_format['texts'].items()
            if text == parts['text']
        )
    if 'parts' in parts:
        return parts['joined_by'].join(str(part['value']) for part in parts['parts'])
    value = round(parts['number'] / parts['scale'] + parts['centre'], 10)
    return int(round(value)) if float(value).is_integer() else value
