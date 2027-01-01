import json

from ...definitions.catalog import (
    get_default_format_definition,
    get_table,
    is_number,
    read_stored_number,
)
from ...domain.errors import InvalidValueError
from ...domain.names import describe_choices, find_closest_name
from ...domain.pitch import format_note_name, parse_note_number
from ..errors import FormatError

FORMAT_DEFINITION = get_default_format_definition()
LOCATION_FIELDS = (('track', 'track', 1), ('pattern', 'pattern', 1), ('position_in_ticks', 'tick', 0))


def collect_field_names(description):
    if isinstance(description, dict):
        current_keys = {description['key']} if isinstance(description.get('key'), str) else set()
        return current_keys | collect_field_names(list(description.values()))
    return set().union(*map(collect_field_names, description)) if isinstance(description, list) else set()


FIELD_NAMES = collect_field_names(FORMAT_DEFINITION['objects'])


def format_value(value):
    return json.dumps(value, default=str)


def format_value_list(values):
    return ', '.join(map(format_value, values))


def format_unknown_field(field, known):
    closest = find_closest_name(field, known)
    if closest is not None:
        return f'Unknown field {format_value(field)}. Did you mean {format_value(closest)}?'
    if not known:
        return f'Unknown field {format_value(field)}'
    return f'Unknown field {format_value(field)}. Known fields are {format_value_list(known)}'


def normalize_pitch_name(text):
    try:
        return format_note_name(parse_note_number(text))
    except InvalidValueError:
        return None


def format_invalid_name(value, names):
    if names == get_table(FORMAT_DEFINITION, 'PANEL_NOTE_NAMES') and isinstance(value, str):
        pitch = normalize_pitch_name(value)
        if pitch is not None:
            return f'Use {format_value(pitch)} for the note {format_value(value)}'
        return f'Invalid note name {format_value(value)}. Use a name such as "C3", "F#3" or "Bb2"'
    return f'{format_value(value)} is not a valid choice. {describe_choices(value, names, format_value)}'


def format_destination_limit(limit, destination):
    type_limit = limit['type']
    parts = limit['by_type'].get(destination.get('type'), {})
    if parts and destination['type'] in type_limit.get('values', ()):
        return 'a %s with %s' % (
            destination['type'],
            ', '.join('%s %s' % (key, format_limit(part)) for key, part in parts.items()),
        )
    return 'a destination of type ' + format_limit(type_limit)


def format_number(value):
    return str(int(value)) if value == int(value) else f'{value:g}'


def format_alternatives(values):
    *others, last = map(format_value, values)
    return f'{", ".join(others)} or {last}' if others else last


def format_part_limit(part):
    return format_alternatives(part['values']) if 'values' in part else f'{part["from"]} to {part["to"]}'


def format_limit(limit, value=None):
    if not isinstance(limit, dict):
        return format_value(limit)
    if limit.get('uses_name_requirements'):
        requirements = FORMAT_DEFINITION['files']['name_requirements']
        minimum = limit.get('min_length', requirements['min_length'])
        maximum = limit.get('max_length', requirements['max_length'])
        return f"{minimum} to {maximum} characters from {format_value(requirements['allowed_characters'])}"
    if limit.get('each_once'):
        return f"each number from {limit['from']} to {limit['to']} exactly once"
    if 'by_type' in limit:
        return format_destination_limit(limit, value if isinstance(value, dict) else {})
    texts = []
    if 'from' in limit and 'to' in limit:
        texts.append(f'{format_number(limit["from"])} to {format_number(limit["to"])}')
    if 'max_length' in limit:
        texts.append(f'at most {limit["max_length"]} characters')
    if 'max_elements' in limit:
        texts.append(f'at most {limit["max_elements"]} items')
    if 'parts' in limit:
        texts.append(' over '.join(map(format_part_limit, limit['parts'])))
    if 'port' in limit:
        cable = f' with cable {format_part_limit(limit["cable"])}' if 'cable' in limit else ''
        texts.append(f'port {format_alternatives(limit["port"]["values"])}{cable}')
    elif 'cable' in limit:
        texts.append(f'cable {format_part_limit(limit["cable"])}')
    if limit.get('values'):
        texts.append(format_value_list(limit['values']))
    if limit.get('allows_null'):
        texts.append('null')
    return ' or '.join(texts) or format_value(limit)


def find_range_fault(field, value, limit):
    value = read_stored_number(value)
    if not isinstance(limit, dict):
        return field, value, limit
    if isinstance(value, list) and 'each_once' not in limit and 'from' in limit:
        for item in value:
            if not is_number(item) or not limit['from'] <= item <= limit['to']:
                return field, item, limit
    if isinstance(value, str) and 'parts' in limit:
        pieces = value.split(limit['joined_by'])
        if len(pieces) == len(limit['parts']) and all(piece.isdigit() for piece in pieces):
            for part, piece in zip(limit['parts'], map(int, pieces)):
                if piece not in part.get('values', [piece]) or not part.get('from', piece) <= piece <= part.get('to', piece):
                    return part['name'], piece, part
    return field, value, limit


def format_range_fault(field, value, limit):
    field, value, limit = find_range_fault(field, value, limit)
    subject = f'{field} ' if field else ''
    if isinstance(limit, dict):
        if isinstance(value, list) and len(value) > limit.get('max_elements', len(value)):
            return f'{len(value)} {field or "items"} exceed the maximum of {limit["max_elements"]}'
        if isinstance(value, str) and len(value) > limit.get('max_length', len(value)):
            return f'{subject}{format_value(value)} exceeds the maximum of {limit["max_length"]} characters'
        if is_number(value) and is_number(limit.get('to')) and value > limit['to']:
            return f'{subject}{format_number(value)} exceeds the maximum of {format_number(limit["to"])}'
        if is_number(value) and is_number(limit.get('from')) and value < limit['from']:
            return f'{subject}{format_number(value)} is below the minimum of {format_number(limit["from"])}'
        if limit.get('values') and field:
            return f'Unknown {field} {format_value(value)}. Choose from {format_limit(limit, value)}'
        if limit.get('values'):
            return f'{format_value(value)} is not a valid choice. Choose from {format_limit(limit, value)}'
    return f'{subject}{format_unsupported_value(value, limit)}'


def format_value_outside_range(value, limit):
    choices = {key: limit[key] for key in ('from', 'to', 'values') if key in limit}
    if 'from' in choices:
        return f'{format_value(value)} is outside {format_limit(choices)}'
    return f'{format_value(value)} is not a valid choice. Choose from {format_limit(choices)}'


def format_refused_value(value, limit):
    if is_number(value) and isinstance(limit, dict) and 'from' in limit:
        return format_value_outside_range(value, limit)
    return format_unsupported_value(value, limit)


def format_unresolved_destination(field, destination, missing):
    destination = destination or {}
    track = f'track {destination["track"] + 1}' if 'track' in destination else ''
    reason = {
        'effect': f'{track} has no effect {destination.get("effect_id")}',
        'parameter': f'effect {destination.get("effect_id")} on {track} has no parameter {destination.get("parameter_index")}',
        'type': f'destination type {destination.get("type")} is unknown',
        'range': f'the range of destination {destination.get("type")} is unknown',
    }[missing]
    return f'{reason}. Choose a different destination'


def format_unsupported_value(value, limit):
    if isinstance(value, list) and isinstance(limit, dict) and len(value) > limit.get('max_elements', len(value)):
        return f'{len(value)} items exceed the maximum of {limit["max_elements"]}'
    return f'{format_value(value)} is not supported. Supported values are {format_limit(limit, value)}'


VALUE_TYPE_NAMES = {
    'name_or_number': 'a name or a number',
    'number': 'a number',
    'text': 'text',
    'list': 'a JSON array',
    'object': 'a JSON object',
}
ERROR_FORMATTERS = {
    'file_ends': lambda error_details: 'The file ended unexpectedly after %d bytes' % error_details['file_size_in_bytes'],
    'text_unended': lambda error_details: 'The text starting at byte %d has no terminating zero byte' % error_details['offset'],
    'const_differs': lambda error_details: (
        'Byte %d is 0x%02x. Expected 0x%02x (%s)'
        % (
            error_details['offset'],
            error_details['found'],
            error_details['expected'],
            error_details['const'].replace('_', ' '),
        )
    ),
    'wrong_tag': lambda error_details: (
        'Byte %d is 0x%02x. Expected 0x%02x (tag of %s)'
        % (error_details['offset'], error_details['found'], error_details['expected'], error_details['object'])
    ),
    'bytes_left': lambda error_details: (
        'Found %d unexpected bytes starting at byte %d' % (error_details['count'], error_details['offset'])
    ),
    'two_versions': lambda error_details: (
        '%s at byte %d has version %s. Expected version %s'
        % (
            error_details['object'],
            error_details['offset'],
            format_value(error_details['version']),
            format_value(error_details['other_version']),
        )
    ),
    'unknown_version': lambda error_details: (
        '%s (tag 0x%02x) at byte %d has version %s. Supported versions are %s'
        % (
            error_details['object'],
            error_details['tag'],
            error_details['offset'],
            format_value(error_details['version']),
            format_value_list(error_details['known']),
        )
    ),
    'unknown_effect_version': lambda error_details: (
        'effect %s at byte %d has version %s. Supported versions are %s'
        % (
            error_details['effect'],
            error_details['offset'],
            format_value(error_details['version']),
            format_value_list(error_details['known']),
        )
    ),
    'no_version': lambda error_details: (
        'Missing version for %s. hapaxOS %s uses %s'
        % (error_details['object'], error_details['release'], format_value(error_details['latest']))
    ),
    'version_not_read': lambda error_details: (
        '%s has version %s. Supported versions are %s'
        % (
            error_details['object'],
            format_value(error_details['version']),
            format_value_list(error_details['known']),
        )
    ),
    'no_effect_version': lambda error_details: (
        'Missing version for effect %s. hapaxOS %s uses %s'
        % (error_details['effect'], error_details['release'], format_value(error_details['latest']))
    ),
    'effect_version_not_read': lambda error_details: (
        'Effect %s has version %s. Supported versions are %s'
        % (
            error_details['effect'],
            format_value(error_details['version']),
            format_value_list(error_details['known']),
        )
    ),
    'effect_version_unwritten': lambda error_details: (
        'Effect %s has version %s. Supported versions are %s'
        % (
            error_details['effect'],
            format_value(error_details['version']),
            format_value_list(error_details['known']),
        )
    ),
    'value_does_not_fit': lambda error_details: format_value_outside_range(
        error_details['value'], error_details['range']
    ),
    'too_large': lambda error_details: (
        f'{format_value(error_details["value"])} is slightly too {"small" if error_details["value"] < 0 else "large"}'
    ),
    'not_whole_code': lambda error_details: (
        f'Expected a whole number. Got {format_value(error_details["value"])}'
    ),
    'wrong_bits': lambda error_details: (
        f'{format_value(error_details["value"])} is not supported. '
        f'Only bits {format_value_list(error_details["bits"])} can be set'
    ),
    'text_has_zero_byte': lambda error_details: f'Text contains a zero byte at index {error_details["index"]}',
    'text_not_latin1': lambda error_details: (
        '%s has characters outside Latin-1' % format_value(error_details['value'])
    ),
    'field_missing': lambda error_details: 'Required field is missing',
    'unknown_field': lambda error_details: format_unknown_field(error_details['field'], error_details['known']),
    'not_an_object': lambda error_details: 'Expected a JSON object. Got %s' % format_value(error_details['value']),
    'not_a_list': lambda error_details: 'Expected a JSON array. Got %s' % format_value(error_details['value']),
    'not_text': lambda error_details: 'Expected text. Got %s' % format_value(error_details['value']),
    'not_byte_list': lambda error_details: (
        'Received %s. Expected a list of %d bytes' % (format_value(error_details['value']), error_details['length'])
    ),
    'wrong_count': lambda error_details: (
        'Received %d items. Expected exactly %d' % (error_details['count'], error_details['expected'])
    ),
    'not_keyed': lambda error_details: (
        f'Expected a JSON object with keys from 0 to {error_details["last"]}. Got {format_value(error_details["value"])}'
    ),
    'keys_not_positions': lambda error_details: (
        'keys %s are not positions 0 to %d'
        % (format_value_list(error_details['keys']), error_details['last'])
    ),
    'too_many': lambda error_details: (
        'Received %d items. The maximum is %d' % (error_details['count'], error_details['max_elements'])
    ),
    'not_name_or_number': lambda error_details: (
        'Expected a number or a name. Got %s' % format_value(error_details['value'])
    ),
    'not_a_name': lambda error_details: format_invalid_name(error_details['value'], error_details['names']),
    'not_a_number': lambda error_details: 'Expected a number. Got %s' % format_value(error_details['value']),
    'not_whole_division': lambda error_details: (
        'Cannot store %s exactly. Use a multiple of 1/%d' % (format_value(error_details['value']), error_details['divisor'])
    ),
    'not_whole_number': lambda error_details: (
        'Expected an integer. Got %s' % format_value(error_details['value'])
    ),
    'below_display_offset': lambda error_details: (
        '%s is below %d, the lowest value'
        % (format_value(error_details['value']), error_details['display_offset'])
    ),
    'not_time_signature': lambda error_details: (
        '%s is not a time signature such as "4/4"' % format_value(error_details['value'])
    ),
    'denominator_not_power_of_two': lambda error_details: (
        'The denominator of %s must be a power of two from 1 to 256' % format_value(error_details['value'])
    ),
    'id_without_type': lambda error_details: (
        'Expected a destination object with a "type" field. Got %s' % format_value(error_details['value'])
    ),
    'out_of_range': lambda error_details: format_refused_value(error_details['value'], error_details['range']),
    'not_a_port': lambda error_details: (
        '%s is not one of %s'
        % (format_value(error_details['value']), format_value_list(error_details['ports']))
    ),
    'cable_not_whole': lambda error_details: (
        'Expected an integer. Got %s' % format_value(error_details['value'])
    ),
    'port_input_not_object': lambda error_details: (
        'Expected a port such as {"port": "A"}. Got %s'
        % format_value(error_details['value'])
    ),
    'not_lane_input': lambda error_details: (
        'Input must be LINKED or a note number from 0 to 127. Got %s' % format_value(error_details['value'])
    ),
    'parameter_count_low': lambda error_details: (
        '%d parameters for the effect %s, at least %d (ON/OFF) expected'
        % (error_details['value'], error_details['type'], error_details['min_parameter_count'])
    ),
    'effect_type_unknown': lambda error_details: 'Unknown effect code %s' % format_value(error_details['value']),
    'lane_cv_fault': lambda error_details: (
        f'Unknown CV/GATE output code {error_details["value"]}. Choose from {", ".join(error_details["names"])}'
    ),
    'file_entry_invalid': lambda error_details: (
        f'Expected the keys "versions" and "content". Got {format_value_list(error_details["keys"]) or "no keys"}'
    ),
    'wrong_value_type': lambda error_details: (
        f'Expected {VALUE_TYPE_NAMES[error_details["expected"]]}. Got {format_value(error_details["value"])}'
    ),
    'not_project_format': lambda error_details: (
        f'Expected "format" to be {format_value(error_details["expected"])}. '
        f'Got {format_value(error_details["found"])}'
    ),
    'unknown_format_version': lambda error_details: (
        'the project has format_version %r. Expected format_version %s'
        % (error_details['version'], ', '.join(map(str, error_details['readable'])))
    ),
    'not_project_text': lambda error_details: (
        f'Expected the keys "format", "format_version" and "files". Got {format_value_list(error_details["keys"])}'
    ),
    'files_not_an_object': lambda error_details: (
        f'Expected "files" to be a JSON object. Got {format_value(error_details["value"])}'
    ),
    'unknown_files': lambda error_details: (
        'files %s are not project files (%s)'
        % (', '.join(error_details['files']), ', '.join(error_details['known']))
    ),
    'output_code_refused': lambda error_details: (
        f'project.dat track {error_details["track"] + 1}: unknown output code {error_details["code"]}'
    ),
    'input_code_refused': lambda error_details: (
        f'project.dat track {error_details["track"] + 1}: unknown input code {error_details["code"]}'
    ),
    'no_step': lambda error_details: (
        f'{error_details["object"]} version {format_value(error_details["version"])} cannot be converted to '
        f'version {format_value(error_details["latest"])}'
    ),
    'no_enclosing_object': lambda error_details: (
        'the format description refers to a field of {object}, but no {object} contains the current field'.format(
            object=error_details['object']
        )
    ),
    'path_missing': lambda error_details: (
        'the format description\'s path %s leads to no field' % error_details['path']
    ),
    'unknown_entry': lambda error_details: (
        'the format description has an unknown entry %s' % json.dumps(error_details['entry'])
    ),
    'unknown_encoding': lambda error_details: (
        'the format description has an unknown encoding %s' % error_details['encoding']
    ),
    'unknown_operation': lambda error_details: (
        'the format description has an unknown operation %s' % json.dumps(error_details['operation'])
    ),
    'unknown_value_operation': lambda error_details: (
        'the format description has an unknown value operation %s' % json.dumps(error_details['operation'])
    ),
    'unknown_condition': lambda error_details: (
        'the format description has an unknown condition %s' % json.dumps(error_details['condition'])
    ),
    'not_shown': lambda error_details: (
        f'The format description does not say how the Hapax shows {error_details["field"]}'
    ),
    'no_absent_value': lambda error_details: 'No default is defined for this field',
    'absent_value_unresolved': lambda error_details: format_unresolved_destination(**error_details),
    'value_not_shown': lambda error_details: (
        f'The Hapax shows no name for {error_details["field"]} {format_value(error_details["value"])}'
    ),
    'text_not_shown': lambda error_details: (
        f'Unknown {error_details["field"]} {format_value(error_details["text"])}. Use the name or number the Hapax shows'
    ),
    'text_out_of_range': lambda error_details: format_range_fault(
        error_details['field'], error_details['value'], error_details['range']
    ),
    'no_parts': lambda error_details: 'This field does not support separate components',
    'value_not_parts': lambda error_details: (
        '%s is not numbers joined by %s'
        % (format_value(error_details['value']), format_value(error_details['joined_by']))
    ),
    'format_type_unknown': lambda error_details: (
        'the format description has an unknown format type %s' % error_details['type']
    ),
    'ram_address': lambda error_details: (
        'the RAM description has an unknown address %s' % json.dumps(error_details['spec'])
    ),
    'ram_value': lambda error_details: (
        'the RAM description has an unknown value type %s' % json.dumps(error_details['spec'])
    ),
    'ram_text_too_long': lambda error_details: (
        'the text in RAM has %d bytes. The maximum is %d' % (error_details['length'], error_details['maximum'])
    ),
    'ram_list': lambda error_details: 'the RAM description has an unknown list %s' % json.dumps(error_details['spec']),
    'ram_field_unknown': lambda error_details: 'the RAM description has no field %s' % error_details['field'],
    'ram_list_unknown': lambda error_details: 'the RAM description has no list %s' % error_details['field'],
}


REFUSALS_NAMING_THE_FIELD = {
    'not_shown',
    'value_not_shown',
    'text_not_shown',
    'text_out_of_range',
    'ram_field_unknown',
    'ram_list_unknown',
}


def format_location(location, entry):
    numbers = [f'{name} {number}' for name, number in location.get('numbers', {}).items()]
    value = (entry or {}).get('content')
    for part in location['path']:
        if isinstance(value, dict):
            value = value.get(str(part))
        else:
            value = (
                value[part] if isinstance(value, list) and isinstance(part, int) and part < len(value) else None
            )
        if isinstance(value, dict):
            numbers += [
                f'{name} {value[key] + first}' for key, name, first in LOCATION_FIELDS if isinstance(value.get(key), int)
            ]
    return ' '.join([location['file'], '.'.join(map(str, location['path']))]).rstrip() + (
        ' (%s)' % ', '.join(numbers) if numbers else ''
    )


def format_error(error, entry=None):
    if not isinstance(error, FormatError):
        return str(error)
    if error.location:
        subject = format_location(error.location, entry)
    else:
        subject = None if error.refusal in REFUSALS_NAMING_THE_FIELD else error.values.get('field')
    text = format_error_message(error, entry)
    return '%s: %s' % (subject, text) if subject else text


def format_error_message(error, entry):
    text = ERROR_FORMATTERS[error.refusal](error.values)
    if error.refusal == 'field_missing' and error.location:
        text += suggest_unknown_field(error, entry)
    return text


def get_value_at_path(value, path):
    for part in path:
        value = value[str(part) if isinstance(value, dict) else part]
    return value


def suggest_unknown_field(error, entry):
    if entry is None:
        return ''
    holder = get_value_at_path(entry['content'], error.location['path'][:-1])
    unknown = [key for key in holder if key not in FIELD_NAMES] if isinstance(holder, dict) else []
    closest_name = find_closest_name(error.values['field'], unknown)
    return '' if closest_name is None else f'. Rename {format_value(closest_name)} to {format_value(error.values["field"])}'


def format_range_warning(file_name, entry, warning):
    location = format_location({'file': file_name, 'path': warning['path']}, entry)
    value, limit = read_stored_number(warning['value']), warning['range']
    field = next(part for part in reversed(warning['path']) if isinstance(part, str) and not part.isdigit())
    if field == 'length_in_ticks':
        if value < 1:
            return f'{location}: {value} is below the minimum of 1 tick'
        return f'{location}: {value} exceeds the maximum of {limit["to"]} ticks'
    if warning.get('destination_type') == 'VELOCITY' and value > limit['to']:
        return f'{location}: velocity {value} exceeds the maximum of {limit["to"]}'
    if field == 'loop_end_in_ticks' and is_number(limit.get('to')) and value > limit['to']:
        return f'{location}: {value} exceeds the pattern length of {limit["to"]} ticks'
    if field == 'elasticity' and value > limit['to']:
        return f'{location}: {format_number(value)}% exceeds the maximum of {format_number(limit["to"])}%'
    if field == 'current_pattern' and value == 16:
        return f'{location}: {value} is the SNAPSHOT pattern'
    return f'{location}: {format_range_fault(None, value, limit)}'
