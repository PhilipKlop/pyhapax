import json

from ...definitions.catalog import (
    find_code_for_name,
    get_default_format_definition,
    get_table,
    read_stored_number,
)
from ...domain.errors import InvalidValueError
from ...domain.names import describe_choices, find_closest_name
from ...domain.pitch import format_note_name, parse_note_number
from ..errors import FormatError

FORMAT_DEFINITION = get_default_format_definition()
LOCATION_FIELDS = ('track', 'pattern', 'position_in_ticks')
ENCODING_DESCRIPTIONS = {
    'u8': 'one byte, 0 to 255',
    'i8': 'one signed byte, -128 to 127',
    'u16': 'two bytes, 0 to 65535',
    'i16': 'two signed bytes, -32768 to 32767',
    'u32': 'four bytes, 0 to 4294967295',
    'f32': 'a 32-bit float',
}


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
    return f'Unknown field {format_value(field)}. {describe_choices(field, known, format_value)}'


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


def format_limit(limit, value=None):
    if not isinstance(limit, dict):
        return format_value(limit)
    if limit.get('uses_name_requirements'):
        requirements = FORMAT_DEFINITION['files']['name_requirements']
        minimum = limit.get('min_length', requirements['min_length'])
        maximum = limit.get('max_length', requirements['max_length'])
        return f"{minimum} to {maximum} characters from {format_value(requirements['allowed_characters'])}"
    if limit.get('requires_named_code'):
        return 'one of the named choices'
    if limit.get('each_once'):
        return f"each number from {limit['from']} to {limit['to']} exactly once"
    if 'by_type' in limit and isinstance(value, dict):
        return format_destination_limit(limit, value)
    texts = []
    if 'from' in limit and 'to' in limit:
        texts.append('%s to %s' % (limit['from'], limit['to']))
    elif 'from' in limit and 'below' in limit:
        texts.append('from %s to less than %s' % (limit['from'], limit['below']))
    if limit.get('values'):
        texts.append(format_value_list(limit['values']))
    if limit.get('allows_null'):
        texts.append('null')
    if 'codes' in limit:
        texts.append(
            'the names of the stored numbers %d to %d' % (limit['codes']['from'], limit['codes']['to'])
        )
    return ' or '.join(texts) or format_value(limit)


ERROR_FORMATTERS = {
    'file_ends': lambda error_details: (
        'The file ends after %d bytes, before a read of %d bytes could finish'
        % (error_details['file_size_in_bytes'], error_details['requested_bytes'])
    ),
    'text_unended': lambda error_details: 'The text starting at byte %d has no terminating zero byte' % error_details['offset'],
    'const_differs': lambda error_details: (
        '%s: 0x%02x at %d, 0x%02x expected'
        % (
            error_details['const'].replace('_', ' '),
            error_details['found'],
            error_details['offset'],
            error_details['expected'],
        )
    ),
    'wrong_tag': lambda error_details: (
        '%s: tag 0x%02x at %d, 0x%02x expected'
        % (
            error_details['object'],
            error_details['found'],
            error_details['offset'],
            error_details['expected'],
        )
    ),
    'bytes_left': lambda error_details: (
        'Found %d unexpected bytes starting at byte %d' % (error_details['count'], error_details['offset'])
    ),
    'two_versions': lambda error_details: (
        '%s at byte %d has version %r. Another %s has version %r. hapaxOS writes one version of '
        'each object in a file'
        % (
            error_details['object'],
            error_details['offset'],
            error_details['version'],
            error_details['object'],
            error_details['other_version'],
        )
    ),
    'unknown_version': lambda error_details: (
        '%s (tag 0x%02x) at byte %d has version %s. Supported versions include %s'
        % (
            error_details['object'],
            error_details['tag'],
            error_details['offset'],
            format_value(error_details['version']),
            format_value_list(error_details['known']),
        )
    ),
    'unknown_effect_version': lambda error_details: (
        'effect %s at byte %d has version %s. Supported versions include %s'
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
        '%s has version %s. Supported versions include %s'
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
        'Effect %s has version %s. Supported versions include %s'
        % (
            error_details['effect'],
            format_value(error_details['version']),
            format_value_list(error_details['known']),
        )
    ),
    'effect_version_unwritten': lambda error_details: (
        'No supported hapaxOS release writes effect %s version %r' % (error_details['effect'], error_details['version'])
    ),
    'value_does_not_fit': lambda error_details: (
        '%s does not fit in %s'
        % (
            format_value(error_details['value']),
            ENCODING_DESCRIPTIONS.get(error_details['encoding'], error_details['encoding']),
        )
    ),
    'invalid_value': lambda error_details: error_details['reason'],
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
        'Use a JSON object with position numbers from 0 to %d as keys' % (error_details['last'],)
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
        'the denominator of %s is not a power of two from 1 to 2^255' % format_value(error_details['value'])
    ),
    'id_without_type': lambda error_details: (
        'Expected a destination object with a "type" field. Got %s' % format_value(error_details['value'])
    ),
    'out_of_range': lambda error_details: (
        '%s is outside the supported range of %s'
        % (format_value(error_details['value']), format_limit(error_details['range'], error_details['value']))
    ),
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
        'a drum lane\'s input is "LINKED", a note number 0 to 127 or {"stored": n}, not %s'
        % format_value(error_details['value'])
    ),
    'parameter_count_low': lambda error_details: (
        '%d parameters for the effect %s, at least %d (ON/OFF) expected'
        % (error_details['value'], error_details['type'], error_details['min_parameter_count'])
    ),
    'effect_type_unknown': lambda error_details: (
        'no release that writes effect slot version %s has an effect %s'
        % (format_value(error_details['version']), format_value(error_details['value']))
    ),
    'lane_cv_fault': lambda error_details: (
        '%r: the Hapax can stop with a fault when displaying a lane whose CV/GATE '
        'output has a nonzero high byte and a low byte outside %d to %d. Valid outputs are %s.'
        % (
            (error_details['value'],)
            + get_low_byte_range(error_details['names'])
            + (', '.join(error_details['names']),)
        )
    ),
    'file_entry_invalid': lambda error_details: 'Each file entry must contain exactly two JSON objects named "versions" and "content"',
    'wrong_value_type': lambda error_details: 'The value has the wrong type for this field',
    'not_project_format': lambda error_details: (
        f'Expected "format" to be {format_value(error_details["expected"])}. '
        f'Got {format_value(error_details["found"])}'
    ),
    'unknown_format_version': lambda error_details: (
        'the project has format_version %r. Expected format_version %s'
        % (error_details['version'], ', '.join(map(str, error_details['readable'])))
    ),
    'not_project_text': lambda error_details: (
        'A project must contain exactly "format", "format_version" and "files". The "files" value must be a JSON object'
    ),
    'unknown_files': lambda error_details: (
        'files %s are not project files (%s)'
        % (', '.join(error_details['files']), ', '.join(error_details['known']))
    ),
    'output_code_refused': lambda error_details: (
        'Cannot upgrade the track with unknown output code %d.' % error_details['code']
    ),
    'input_code_refused': lambda error_details: (
        'Cannot upgrade the track with unknown input code %d.' % error_details['code']
    ),
    'no_step': lambda error_details: (
        '%s %s version %r: no update step to version %r'
        % (error_details['file'], error_details['object'], error_details['version'], error_details['latest'])
    ),
    'no_enclosing_object': lambda error_details: (
        'the format description refers to a field of %s outside one' % error_details['object']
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
    'not_shown': lambda error_details: 'No panel display format is defined for this field',
    'no_absent_value': lambda error_details: 'No default is defined for this field',
    'absent_value_unresolved': lambda error_details: 'Cannot determine the value range for this destination',
    'value_not_shown': lambda error_details: (
        'No panel label is defined for %s' % (json.dumps(error_details['value']))
    ),
    'text_not_shown': lambda error_details: 'Unknown panel label %s' % (json.dumps(error_details['text'])),
    'text_out_of_range': lambda error_details: (
        '%s is outside the panel\'s range, %s'
        % (format_value(error_details['value']), format_limit(error_details['range']))
    ),
    'no_parts': lambda error_details: 'This field does not support separate components',
    'value_not_parts': lambda error_details: (
        '%s is not numbers joined by %s'
        % (format_value(error_details['value']), format_value(error_details['joined_by']))
    ),
    'format_type_unknown': lambda error_details: (
        'the format description has an unknown format type %s' % error_details['type']
    ),
}


def get_low_byte_range(names):
    codes = [find_code_for_name(name, get_table(FORMAT_DEFINITION, 'LANE_CV_OUTPUTS')) & 0xFF for name in names]
    return min(codes), max(codes)


def format_location(location, entry):
    numbers, value = [], (entry or {}).get('content')
    for part in location['path']:
        if isinstance(value, dict):
            value = value.get(str(part))
        else:
            value = (
                value[part] if isinstance(value, list) and isinstance(part, int) and part < len(value) else None
            )
        if isinstance(value, dict):
            numbers += [
                '%s %s' % (key, value[key]) for key in LOCATION_FIELDS if isinstance(value.get(key), int)
            ]
    return ' '.join([location['file'], '.'.join(map(str, location['path']))]).rstrip() + (
        ' (%s)' % ', '.join(numbers) if numbers else ''
    )


def format_error(error, entry=None):
    if not isinstance(error, FormatError):
        return str(error)
    subject = format_location(error.location, entry) if error.location else error.values.get('field')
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
    value = read_stored_number(warning['value'])
    if warning['path'][-1:] == ['length_in_ticks']:
        if value == 0 and file_name == 'mpe.dat':
            return f'{location}: A zero-length MPE or AFTR note can sound until STOP.'
        if value == 0:
            return f'{location}: A length of 0 ticks plays for only a few milliseconds.'
        duration = 'one pattern' if file_name == 'mpe.dat' else 'one loop'
        return f'{location}: Stored length {value} ticks. Playback limits the note to {duration}.'
    if warning.get('destination_type') == 'VELOCITY':
        return f'{location}: {format_value(value)} is stored. The Hapax sends velocity 127 for values above 127.'
    if warning['path'][-1:] == ['loop_end_in_ticks'] and isinstance(warning['range'].get('to'), int):
        return f"{location}: {format_value(value)} is stored. Playback loops at the pattern end, tick {warning['range']['to']}."
    if warning['path'][-1:] == ['elasticity'] and value > 200:
        return f'{location}: {value}% is stored, but Hapax plays at 200%.'
    if warning['path'][-1:] == ['current_pattern'] and value == 16:
        return f'{location}: 16 selects the SNAPSHOT pattern. The numbered patterns use indices 0 to 15.'
    return f"{location}: {format_value(value)} is outside the panel's range, {format_limit(warning['range'], value)}"
