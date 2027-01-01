from ...definitions.catalog import (
    find_field_definition,
    get_latest_firmware_release,
    get_name_for_code,
    get_release_sort_key,
    get_stored_code,
    has_code_name,
    is_integer,
    is_number,
    is_stored_code,
    list_names,
    parse_path,
    read_stored_number,
)
from .numbers import decode_field_value


def get_field_definition_for_release(field_definition, firmware_release):
    for earlier in field_definition.get('earlier_definitions', []):
        if get_release_sort_key(firmware_release) <= get_release_sort_key(earlier['through_release']):
            return earlier
    return field_definition


def get_panel_range(field_definition, firmware_release):
    return get_field_definition_for_release(field_definition, firmware_release).get('panel_range')


def has_storable_ranges(format_definition, firmware_release):
    return bool(format_definition['releases'][firmware_release].get('has_storable_ranges'))


def get_storable_range(field_definition, firmware_release):
    return get_field_definition_for_release(field_definition, firmware_release).get('storable_range')


def is_valid_name(format_definition, value, min_length=None, max_length=None):
    rule = format_definition['files']['name_requirements']
    min_length = rule['min_length'] if min_length is None else min_length
    max_length = rule['max_length'] if max_length is None else max_length
    return (
        isinstance(value, str)
        and min_length <= len(value) <= max_length
        and all(character in rule['allowed_characters'] for character in value)
    )


class RangeContext:
    def __init__(
        self,
        format_definition,
        firmware_release,
        entry,
        names,
        holder,
        ancestors,
        position,
        resolve_context_quantity,
        get_range=get_storable_range,
    ):
        self.format_definition, self.firmware_release, self.entry, self.names = (
            format_definition,
            firmware_release,
            entry,
            names,
        )
        self.holder, self.ancestors, self.position, self.resolve_context_quantity = (
            holder,
            ancestors,
            position,
            resolve_context_quantity,
        )
        self.get_range = get_range

    def get_stored_code(self, value):
        if self.names is not None:
            code = get_stored_code(value, self.names)
            if code is not value:
                return code
        display_offset = self.entry.get('display_offset')
        if display_offset is not None and is_integer(value) and value >= display_offset:
            return value - display_offset
        return value

    def resolve_quantity(self, quantity_name):
        return quantity_name if is_number(quantity_name) else self.resolve_context_quantity(quantity_name)


def resolve_field_range(range_definition, range_context):
    if not isinstance(range_definition, dict):
        return range_definition
    if 'same_as' in range_definition and range_context.ancestors:
        sibling = find_field_definition(
            range_context.format_definition,
            range_context.ancestors[-1][0],
            (range_definition['same_as'],),
            range_context.ancestors[-1][1],
        )
        return (
            resolve_field_range(range_context.get_range(sibling, range_context.firmware_release), range_context)
            if sibling is not None
            else range_definition
        )
    if 'by_effect' in range_definition:
        return range_context.resolve_context_quantity(
            'effect_parameter_storable_ranges' if range_definition['by_effect'] == 'storable_range' else 'effect_parameter_panel_ranges'
        )
    if 'by_curve' in range_definition:
        return range_definition['by_curve'].get(range_context.resolve_context_quantity('curve'))
    if 'by_destination' in range_definition:
        lane = range_context.resolve_context_quantity('destination')
        if isinstance(lane, dict):
            destination_range = range_definition['by_destination'].get(
                lane.get('type'), range_definition['by_destination'].get(str(lane.get('type')))
            )
            return (
                destination_range['by_bits'].get(str(lane.get('bits')))
                if destination_range and 'by_bits' in destination_range
                else destination_range
            )
    return range_definition


def resolve_shown_range(range_definition, range_context):
    resolved = resolve_field_range(range_definition, range_context)
    if not isinstance(resolved, dict):
        return resolved
    shown, names = dict(resolved), range_context.names
    if 'effect_parameter_defaults' in shown:
        expected = range_context.resolve_context_quantity('effect_parameter_defaults')
        if expected is not None:
            return {'values': [expected[shown['effect_parameter_defaults']]]}
    if names is not None and 'codes' in shown:
        codes = shown.pop('codes')
        shown['values'] = [
            *shown.get('values', []),
            *(get_name_for_code(code, names) for code in range(codes['from'], codes['to'] + 1)),
        ]
    elif 'codes' in shown:
        codes = shown.pop('codes')
        shown.update({'from': codes['from'], 'to': codes['to']})
    if names is not None and shown.get('requires_named_code'):
        del shown['requires_named_code']
        shown['values'] = [*shown.get('values', []), *list_names(names)]
    upper_bound = range_context.resolve_quantity(shown['below']) if 'below' in shown else None
    if upper_bound is not None:
        del shown['below']
        shown['to'] = upper_bound - 1
    if 'to' in shown:
        maximum = range_context.resolve_quantity(shown['to'])
        shown['to'] = shown['to'] if maximum is None else maximum
    return shown


def split_value_parts(range_definition, value):
    if not isinstance(value, str):
        return None
    pieces = value.split(range_definition['joined_by'])
    if len(pieces) != len(range_definition['parts']) or not all(
        component.lstrip('-').isdigit() for component in pieces
    ):
        return None
    return [int(component) for component in pieces]


def is_in_range(range_definition, value, range_context):
    if range_definition is None:
        return True
    if is_stored_code(value) and 'codes' not in range_definition and not range_definition.get('requires_named_code'):
        code = read_stored_number(value)
        if not is_integer(code):
            return False
        value = decode_field_value(code, range_context.entry, range_context.names)
    if value is None:
        null_named = range_context.names is not None and None in list_names(range_context.names)
        return (
            bool(range_definition.get('allows_null'))
            or None in range_definition.get('values', [])
            or (null_named and (range_definition.get('requires_named_code') or 'codes' in range_definition))
        )
    if value in range_definition.get('values', []):
        return True
    if 'same_as' in range_definition:
        sibling = (
            find_field_definition(
                range_context.format_definition,
                range_context.ancestors[-1][0],
                (range_definition['same_as'],),
                range_context.ancestors[-1][1],
            )
            if range_context.ancestors
            else None
        )
        return sibling is None or is_in_range(
            range_context.get_range(sibling, range_context.firmware_release), value, range_context
        )
    if 'by_destination' in range_definition:
        lane = range_context.resolve_context_quantity('destination')
        if not isinstance(lane, dict):
            return True
        destination_range = range_definition['by_destination'].get(
            lane.get('type'), range_definition['by_destination'].get(str(lane.get('type')))
        )
        if destination_range and 'by_bits' in destination_range:
            destination_range = destination_range['by_bits'].get(str(lane.get('bits')))
        return is_in_range(destination_range, value, range_context)
    if 'by_curve' in range_definition:
        return is_in_range(
            range_definition['by_curve'].get(range_context.resolve_context_quantity('curve')),
            value,
            range_context,
        )
    if 'by_effect' in range_definition:
        return is_in_range(
            range_context.resolve_context_quantity(
                'effect_parameter_storable_ranges' if range_definition['by_effect'] == 'storable_range' else 'effect_parameter_panel_ranges'
            ),
            value,
            range_context,
        )
    if 'effect_parameter_defaults' in range_definition:
        expected = range_context.resolve_context_quantity('effect_parameter_defaults')
        return expected is None or value == expected[range_definition['effect_parameter_defaults']]
    if 'position' in range_definition and value != range_context.position:
        return False
    if isinstance(value, list):
        if 'max_elements' in range_definition and len(value) > range_definition['max_elements']:
            return False
        if 'each_once' in range_definition:
            return sorted(value) == list(range(range_definition['from'], range_definition['to'] + 1))
        if 'from' in range_definition and all(is_number(field_value) for field_value in value):
            return all(is_in_range(dict(range_definition), field_value, range_context) for field_value in value)
        return True
    if isinstance(value, dict) and not is_stored_code(value):
        parts = dict(range_definition, **range_definition.get('by_type', {}).get(value.get('type'), {}))
        return all(
            is_in_range(parts.get(part), field_value, range_context)
            for part, field_value in value.items()
            if isinstance(parts.get(part), dict)
        )
    if 'uses_name_requirements' in range_definition:
        return is_valid_name(
            range_context.format_definition,
            value,
            range_definition.get('min_length'),
            range_definition.get('max_length'),
        )
    if 'max_length' in range_definition:
        return (
            isinstance(value, str)
            and range_definition.get('min_length', 0) <= len(value) <= range_definition['max_length']
        )
    if 'parts' in range_definition:
        pieces = split_value_parts(range_definition, value)
        return pieces is not None and all(
            is_in_range(part, piece, range_context) for part, piece in zip(range_definition['parts'], pieces)
        )
    if 'codes' in range_definition:
        code = range_context.get_stored_code(value)
        return is_integer(code) and range_definition['codes']['from'] <= code <= range_definition['codes']['to']
    if range_definition.get('requires_named_code'):
        return has_code_name(range_context.get_stored_code(value), range_context.names)
    if 'from' in range_definition or 'to' in range_definition or 'below' in range_definition:
        if not is_number(value):
            return False
        if 'from' in range_definition and value < range_definition['from']:
            return False
        if 'to' in range_definition:
            upper_bound = range_context.resolve_quantity(range_definition['to'])
            if upper_bound is not None and value > upper_bound:
                return False
        if 'below' in range_definition:
            upper_bound = range_context.resolve_quantity(range_definition['below'])
            if upper_bound is not None and value >= upper_bound:
                return False
        return True
    if 'values' in range_definition:
        return False
    return True


def resolve_effect_parameter(format_definition, context):
    release_definition = format_definition['releases'][get_latest_firmware_release(format_definition)]
    if 'effect' in context:
        return release_definition, context['effect'], context['parameter']
    effect, parameter_offset = resolve_destination_effect(
        get_destination_track(context, context.get('destination')), context.get('destination')
    )
    return release_definition, effect, parameter_offset


def get_effect_table_entry(release_definition, table_name, effect, parameter_offset):
    if parameter_offset is None:
        return None
    if table_name == 'effect_parameter_storable_ranges':
        ranges, parameters = (
            release_definition.get(table_name),
            release_definition['effect_parameter_defaults'].get(effect, []),
        )
        if ranges is None or parameter_offset >= len(parameters):
            return None
        return ranges['exceptions'].get(effect, {}).get(parameters[parameter_offset][0], ranges['default'])
    entries = release_definition.get(table_name, {}).get(effect)
    return entries[parameter_offset] if entries and parameter_offset < len(entries) else None


def get_destination_track(context, destination):
    if 'tracks' not in context:
        return context.get('track')
    index = (destination or {}).get('track')
    return context['tracks'][index] if is_integer(index) and 0 <= index < len(context['tracks']) else None


def resolve_destination_effect(track, destination):
    if not isinstance(destination, dict) or destination.get('type') != 'FX':
        return None, None
    _, slot = find_effect_slot(track, destination.get('effect_id'))
    positions = [
        parameter_offset
        for parameter_offset, parameter in enumerate((slot or {}).get('parameters', []))
        if parameter.get('index') == destination.get('parameter_index')
    ]
    return ((slot or {}).get('type'), positions[0]) if positions else (None, None)


def find_effect_slot(track, effect_id):
    slots = ((track or {}).get('effects') or {}).get('slots') or {}
    items = slots.items() if isinstance(slots, dict) else enumerate(slots)
    return next(
        ((int(field_key), slot) for field_key, slot in items if slot and slot.get('effect_id') == effect_id),
        (None, None),
    )


def is_field_active(format_definition, owner, path, context=None):
    context = context or {}
    path = tuple(path)
    if owner == 'parameter':
        release_definition, effect, parameter_offset = resolve_effect_parameter(format_definition, context)
        conditions = release_definition.get('effect_parameter_activation_conditions', {}).get(effect) or []
        condition = conditions[parameter_offset] if parameter_offset < len(conditions) else None
        return condition is None or is_condition_met(condition, context)
    for prefix_length in range(1, len(path) + 1):
        field_definition = find_field_definition(format_definition, owner, path[:prefix_length])
        if (
            field_definition is not None
            and 'active_when' in field_definition
            and not is_condition_met(field_definition['active_when'], context)
        ):
            return False
    return True


def is_condition_met(condition, context):
    if 'all' in condition:
        return all(is_condition_met(subcondition, context) for subcondition in condition['all'])
    if 'any' in condition:
        return any(is_condition_met(subcondition, context) for subcondition in condition['any'])
    has_value, value = (
        find_parameter_value(condition['parameter'], context)
        if 'parameter' in condition
        else find_condition_value(condition['field'], context)
    )
    if not has_value:
        return True
    expected_values = [
        condition[field_key] for field_key in ('is', 'not') if field_key in condition
    ] or condition['one_of']
    expected_values = [
        find_condition_value(expected_value['field'], context)
        if isinstance(expected_value, dict) and 'field' in expected_value
        else (True, expected_value)
        for expected_value in expected_values
    ]
    if not all(present for present, _ in expected_values):
        return True
    if 'not' in condition:
        return not are_values_equal(value, expected_values[0][1])
    return any(are_values_equal(value, expected_value) for _, expected_value in expected_values)


def find_parameter_value(name, context):
    parameters = (context.get('slot') or {}).get('parameters') or []
    parameter_entry = next(
        (
            parameter
            for parameter in parameters
            if isinstance(parameter, dict) and parameter.get('name') == name and 'value' in parameter
        ),
        None,
    )
    return (True, parameter_entry['value']) if parameter_entry else (False, None)


def find_condition_value(field, context):
    tokens = parse_path(field)
    if len(tokens) > 1 and tokens[0] in ('track', 'project'):
        value, tokens = context.get(tokens[0]), tokens[1:]
    else:
        value = context.get('holder')
    for token in tokens:
        if isinstance(value, dict) and token in value:
            value = value[token]
        elif isinstance(value, list) and is_integer(token) and 0 <= token < len(value):
            value = value[token]
        else:
            return False, None
    return True, value


def are_values_equal(value, expected_value):
    if isinstance(value, bool) and is_integer(expected_value):
        return int(value) == expected_value
    if is_number(value) and is_number(expected_value):
        return value == expected_value
    return type(value) is type(expected_value) and value == expected_value
