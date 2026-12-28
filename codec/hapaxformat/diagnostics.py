import difflib
import json

from ...definitions.catalog import (
    find_code_for_name,
    get_default_format_definition,
    get_table,
    read_stored_number,
)
from ...domain.errors import InvalidValueError
from ...domain.pitch import format_note_name, parse_note_number
from ..errors import FormatError

FORMAT_DEFINITION = get_default_format_definition()
LOCATION_FIELDS = ('track', 'pattern', 'position_in_ticks')
MAX_LISTED_NAMES = 16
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
    return json.dumps(value)


def format_value_list(values):
    return ', '.join(map(format_value, values))


def find_closest_name(name, names):
    by_text = {str(candidate).upper(): candidate for candidate in names if candidate is not None}
    matches = difflib.get_close_matches(str(name).upper(), list(by_text), 1)
    return by_text[matches[0]] if matches else None


def format_name_suggestions(noun, name, names):
    closest_name = find_closest_name(name, names)
    texts = []
    if closest_name is not None:
        texts.append('the nearest %s is %s' % (noun, format_value(closest_name)))
    if len(names) <= MAX_LISTED_NAMES or closest_name is None:
        texts.append('the %ss are %s' % (noun, format_value_list(names)))
    return '; '.join(texts)


def normalize_pitch_name(text):
    try:
        return format_note_name(parse_note_number(text))
    except InvalidValueError:
        return None


def format_invalid_name(value, names):
    if names == get_table(FORMAT_DEFINITION, 'PANEL_NOTE_NAMES') and isinstance(value, str):
        pitch = normalize_pitch_name(value)
        return '%s is not a pitch; a pitch is written like "C3", "C#3" or "C10"%s' % (
            format_value(value),
            '' if pitch is None else ', and this one is %s' % format_value(pitch),
        )
    if any(isinstance(name, (int, float)) for name in names):
        return '%s is not a value of this field; the values the format names are %s' % (
            format_value(value),
            format_value_list(names),
        )
    return '%s is not a name of this field; %s' % (
        format_value(value),
        format_name_suggestions('name', value, names),
    )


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
        'file ends at %d, %d more bytes wanted'
        % (error_details['file_size_in_bytes'], error_details['requested_bytes'])
    ),
    'text_unended': lambda error_details: 'string at %d has no end' % error_details['offset'],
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
        '%d bytes left after the end, at %d' % (error_details['count'], error_details['offset'])
    ),
    'two_versions': lambda error_details: (
        '%s at %d has version %r, another %s in the file %r; hapaxOS writes one version of '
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
        '%s (tag 0x%02x) at %d has version %s; this codec knows %s'
        % (
            error_details['object'],
            error_details['tag'],
            error_details['offset'],
            format_value(error_details['version']),
            format_value_list(error_details['known']),
        )
    ),
    'unknown_effect_version': lambda error_details: (
        'effect %s at %d has version %s; this codec knows %s'
        % (
            error_details['effect'],
            error_details['offset'],
            format_value(error_details['version']),
            format_value_list(error_details['known']),
        )
    ),
    'no_version': lambda error_details: (
        'versions gives no version for %s; hapaxOS %s writes %s'
        % (error_details['object'], error_details['release'], format_value(error_details['latest']))
    ),
    'version_not_read': lambda error_details: (
        'versions gives %s version %s; this codec knows %s'
        % (
            error_details['object'],
            format_value(error_details['version']),
            format_value_list(error_details['known']),
        )
    ),
    'no_effect_version': lambda error_details: (
        'versions gives no version for effect %s; hapaxOS %s writes %s'
        % (error_details['effect'], error_details['release'], format_value(error_details['latest']))
    ),
    'effect_version_not_read': lambda error_details: (
        'versions gives effect %s version %s; this codec knows %s'
        % (
            error_details['effect'],
            format_value(error_details['version']),
            format_value_list(error_details['known']),
        )
    ),
    'effect_version_unwritten': lambda error_details: (
        'effect %s version %r, which no release writes' % (error_details['effect'], error_details['version'])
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
    'field_missing': lambda error_details: 'the field is missing',
    'unknown_field': lambda error_details: (
        'the format has no such field here; '
        + format_name_suggestions('field', error_details['field'], error_details['known'])
    ),
    'not_an_object': lambda error_details: '%s in place of an object' % format_value(error_details['value']),
    'not_a_list': lambda error_details: '%s in place of a list' % format_value(error_details['value']),
    'not_text': lambda error_details: '%s in place of a string' % format_value(error_details['value']),
    'not_byte_list': lambda error_details: (
        '%s in place of a list of %d bytes' % (format_value(error_details['value']), error_details['length'])
    ),
    'wrong_count': lambda error_details: (
        '%d items, %d expected' % (error_details['count'], error_details['expected'])
    ),
    'not_keyed': lambda error_details: (
        'an object keyed by position (0 to %d) expected' % (error_details['last'],)
    ),
    'keys_not_positions': lambda error_details: (
        'keys %s are not positions 0 to %d'
        % (format_value_list(error_details['keys']), error_details['last'])
    ),
    'too_many': lambda error_details: (
        '%d items, at most %d' % (error_details['count'], error_details['max_elements'])
    ),
    'not_name_or_number': lambda error_details: (
        '%s is neither a number nor a name' % format_value(error_details['value'])
    ),
    'not_a_name': lambda error_details: format_invalid_name(error_details['value'], error_details['names']),
    'not_a_number': lambda error_details: '%s in place of a number' % format_value(error_details['value']),
    'not_whole_division': lambda error_details: (
        '%s is not a whole number of 1/%d' % (format_value(error_details['value']), error_details['divisor'])
    ),
    'not_whole_number': lambda error_details: (
        '%s in place of a whole number' % format_value(error_details['value'])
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
        'a destination is an object with a type, not %s' % format_value(error_details['value'])
    ),
    'out_of_range': lambda error_details: (
        '%s is outside the values hapaxOS keeps, %s'
        % (format_value(error_details['value']), format_limit(error_details['range'], error_details['value']))
    ),
    'not_a_port': lambda error_details: (
        '%s is not one of %s'
        % (format_value(error_details['value']), format_value_list(error_details['ports']))
    ),
    'cable_not_whole': lambda error_details: (
        '%s in place of a whole number' % format_value(error_details['value'])
    ),
    'port_input_not_object': lambda error_details: (
        '%s stands for a port, which is written as an object such as {"port": "A"}'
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
    'file_entry_invalid': lambda error_details: 'a file is an object with the objects versions and content',
    'wrong_value_type': lambda error_details: 'the value has the wrong type',
    'not_project_format': lambda error_details: (
        'the JSON\'s format is %r, not %r' % (error_details['found'], error_details['expected'])
    ),
    'unknown_format_version': lambda error_details: (
        'the project has format_version %r. Expected format_version %s'
        % (error_details['version'], ', '.join(map(str, error_details['readable'])))
    ),
    'not_project_text': lambda error_details: (
        'a project\'s text file has the keys format, format_version and files'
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
    'not_shown': lambda error_details: 'the format description gives no format',
    'no_absent_value': lambda error_details: 'the format description gives no value for a missing value',
    'absent_value_unresolved': lambda error_details: 'no range of numbers for the destination',
    'value_not_shown': lambda error_details: (
        'the format gives no text for %s' % (json.dumps(error_details['value']))
    ),
    'text_not_shown': lambda error_details: 'no value is shown as %s' % (json.dumps(error_details['text'])),
    'text_out_of_range': lambda error_details: (
        '%s is outside the panel\'s range, %s'
        % (format_value(error_details['value']), format_limit(error_details['range']))
    ),
    'no_parts': lambda error_details: 'the value has no parts',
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
    return '' if closest_name is None else ', and the format has no field %s' % closest_name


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
