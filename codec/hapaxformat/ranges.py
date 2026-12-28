from ...definitions.catalog import (
    calculate_pads_per_sixteenth_note,
    is_integer,
)
from ..errors import FormatError
from .fields import (
    RangeContext,
    get_effect_table_entry,
    get_panel_range,
    get_storable_range,
    has_storable_ranges,
    is_condition_met,
    is_in_range,
    resolve_destination_effect,
    resolve_field_range,
)


def resolve_quantity(codec, name, firmware_release, holder):
    objects = [ancestor for _, _, ancestor in reversed(codec.object_stack) if isinstance(ancestor, dict)]
    enclosing_objects = ([holder] if isinstance(holder, dict) else []) + objects
    if name == 'destination':
        return next(
            (
                enclosing_object['destination']
                for enclosing_object in enclosing_objects
                if isinstance(enclosing_object.get('destination'), dict)
            ),
            None,
        )
    if name == 'curve':
        return codec.path[codec.path.index('curves') + 1] if 'curves' in codec.path else None
    if name == 'length_in_ticks':
        pattern = next(
            (
                enclosing_object
                for enclosing_object in enclosing_objects
                if 'length_in_sixteenth_notes' in enclosing_object
            ),
            None,
        ) or find_current_pattern(enclosing_objects)
        return (
            pattern['length_in_sixteenth_notes']
            * codec.format_definition['files']['units']['ticks_per_sixteenth_note']
            if pattern
            else None
        )
    if name == 'note_length_in_ticks':
        note = next(
            (
                enclosing_object
                for enclosing_object in enclosing_objects
                if 'curves' in enclosing_object and 'length_in_ticks' in enclosing_object
            ),
            None,
        )
        return note['length_in_ticks'] if note else None
    if name == 'pages':
        track = next(
            (
                enclosing_object
                for enclosing_object in enclosing_objects
                if 'step_resolution' in enclosing_object and 'patterns' in enclosing_object
            ),
            None,
        )
        if track is None:
            return None
        pattern = next(
            (
                pattern_entry
                for pattern_entry in track['patterns']
                if pattern_entry.get('number') == track.get('current_pattern')
            ),
            None,
        )
        pads = calculate_pads_per_sixteenth_note(track['step_resolution'])
        if pattern is None or pads is None:
            return None
        return -(-pattern['length_in_sixteenth_notes'] * pads // 16)
    if name in (
        'effect_parameter_panel_ranges',
        'effect_parameter_storable_ranges',
        'effect_parameter_defaults',
    ):
        slot = next(
            (
                enclosing_object
                for enclosing_object in enclosing_objects
                if 'type' in enclosing_object and 'parameters' in enclosing_object
            ),
            None,
        ) or find_current_effect_slot(codec)
        if slot is not None and 'parameters' in codec.path:
            effect, parameter_offset = slot['type'], codec.path[codec.path.index('parameters') + 1]
        else:
            track = next(
                (
                    enclosing_object
                    for ancestor_type, _, enclosing_object in reversed(codec.object_stack)
                    if ancestor_type == 'track' and isinstance(enclosing_object, dict)
                ),
                None,
            )
            effect, parameter_offset = resolve_destination_effect(
                track, codec.resolve_quantity('destination', firmware_release, holder)
            )
        if effect is None:
            return None
        return get_effect_table_entry(
            codec.format_definition['releases'][firmware_release], name, effect, parameter_offset
        )
    return None


def find_current_pattern(enclosing_objects):
    track = next(
        (
            enclosing_object
            for enclosing_object in enclosing_objects
            if 'current_pattern' in enclosing_object and 'patterns' in enclosing_object
        ),
        None,
    )
    if track is None:
        return None
    return next(
        (
            pattern_entry
            for pattern_entry in track['patterns']
            if isinstance(pattern_entry, dict)
            and pattern_entry.get('number') == track['current_pattern']
            and 'length_in_sixteenth_notes' in pattern_entry
        ),
        None,
    )


def find_current_effect_slot(codec):
    track = next(
        (
            enclosing_object
            for ancestor_type, _, enclosing_object in reversed(codec.object_stack)
            if ancestor_type == 'track' and isinstance(enclosing_object, dict)
        ),
        None,
    )
    if track is None or 'slots' not in codec.path:
        return None
    key = codec.path[codec.path.index('slots') + 1]
    slots = track.get('effects', {}).get('slots')
    if isinstance(slots, dict):
        return slots.get(str(key))
    return slots[key] if isinstance(slots, list) and is_integer(key) and key < len(slots) else None


def validate_storable_range(codec, field_definition, field_value, holder):
    if not codec.compatible_releases:
        return
    if (
        field_value is None
        and 'optional' in field_definition
        and 'allows_null' not in (field_definition.get('storable_range') or {})
    ):
        return
    names_entry = (
        field_definition.get('optional')
        if isinstance(field_definition.get('optional'), dict)
        else field_definition
    )
    names = codec.resolve_names(names_entry.get('names'))
    position = codec.list_indices[-1] if codec.list_indices else None
    for firmware_release in codec.compatible_releases:
        if not has_storable_ranges(codec.format_definition, firmware_release):
            return
        context = RangeContext(
            codec.format_definition,
            firmware_release,
            names_entry,
            names,
            holder,
            list(codec.object_stack),
            position,
            lambda quantity_name, candidate_release=firmware_release: codec.resolve_quantity(
                quantity_name, candidate_release, holder
            ),
        )
        storable_range = get_storable_range(field_definition, firmware_release)
        if storable_range is None or is_in_range(storable_range, field_value, context):
            return
    raise FormatError(
        'out_of_range',
        field=field_definition.get('key', codec.path[-1]),
        value=field_value,
        range=resolve_field_range(
            get_storable_range(field_definition, codec.compatible_releases[-1]), context
        ),
    )


def is_value_active(codec, field_definition, holder):
    ancestors = {object_type: ancestor for object_type, _, ancestor in codec.object_stack}
    return 'active_when' not in field_definition or is_condition_met(
        field_definition['active_when'],
        {'holder': holder, 'track': ancestors.get('track'), 'project': ancestors.get('project_file')},
    )


def warn_if_outside_panel_range(codec, field_definition, field_value, holder):
    if (
        codec.warnings is None
        or not codec.compatible_releases
        or (field_value is None and 'optional' in field_definition)
    ):
        return
    firmware_release = codec.compatible_releases[-1]
    panel_range = get_panel_range(field_definition, firmware_release)
    if (
        panel_range is None
        or 'no_panel_control' in panel_range
        or not is_value_active(codec, field_definition, holder)
    ):
        return
    names_entry = (
        field_definition.get('optional')
        if isinstance(field_definition.get('optional'), dict)
        else field_definition
    )
    context = RangeContext(
        codec.format_definition,
        firmware_release,
        names_entry,
        codec.resolve_names(names_entry.get('names')),
        holder,
        list(codec.object_stack),
        codec.list_indices[-1] if codec.list_indices else None,
        lambda quantity_name: codec.resolve_quantity(quantity_name, firmware_release, holder),
        get_panel_range,
    )
    if not is_in_range(panel_range, field_value, context):
        limit = resolve_field_range(panel_range, context)
        if isinstance(limit, dict) and limit.get('to') == 'note_length_in_ticks':
            return
        warning = dict(path=list(codec.path), value=field_value, range=limit)
        if 'by_destination' in panel_range:
            destination = context.resolve_quantity('destination')
            if isinstance(destination, dict):
                warning['destination_type'] = destination.get('type')
        if isinstance(limit, dict) and limit.get('to') == 'length_in_ticks':
            maximum = context.resolve_quantity(limit['to'])
            if maximum is not None:
                warning['range'] = dict(limit, to=maximum)
        codec.warnings.append(warning)
