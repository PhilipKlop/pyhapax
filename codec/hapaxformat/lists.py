from ...definitions.catalog import (
    EFFECT_KEY_PREFIX,
    get_effect_parameter_count,
    get_name_for_code,
    is_integer,
    list_known_object_versions,
)
from ..errors import FormatError
from .ranges import warn_if_outside_panel_range
from .streams import STRUCT_CODES_BY_ENCODING


def get_list_count(codec, field_definition, project_object):
    count = field_definition['count']
    if is_integer(count):
        return count
    if 'field' in count:
        return codec.field_codes_by_object_id[id(project_object)][count['field']][0]
    if 'parameter_count_for_effect_field' in count:
        code, names = codec.get_field_code(project_object, count['parameter_count_for_effect_field'])
        effect = get_name_for_code(code, names)
        object_version = codec.object_versions.get('effects', {}).get(effect)
        count_source = get_effect_parameter_count(codec.format_definition, effect, object_version)
        if count_source is None:
            raise FormatError(
                'effect_version_unwritten',
                effect=effect,
                version=object_version,
                known=list_known_object_versions(codec.format_definition, EFFECT_KEY_PREFIX + effect),
            )
        return count_source + count.get('add', 0)
    return None


def process_list_item(codec, field_definition, field_value, position):
    codec.list_indices.append(position)
    codec.path.append(position)
    result = codec.process_value(field_definition, field_value, None)
    codec.path.pop()
    codec.list_indices.pop()
    return result


def process_list(codec, field_definition, field_value, project_object):
    item_definition = field_definition['list']
    shape = field_definition.get('shape', 'list')
    count = get_list_count(codec, field_definition, project_object)
    key = field_definition.get('key')
    if codec.io.reading:
        if count is None:
            count = codec.io.read_count(
                STRUCT_CODES_BY_ENCODING[field_definition['count']['prefix']], field_definition
            )
        items = [process_list_item(codec, item_definition, None, item_index) for item_index in range(count)]
        if shape == 'keyed':
            return {
                str(item_index): item_value
                for item_index, item_value in enumerate(items)
                if item_value is not None
            }
        if shape == 'stack':
            while items and items[-1] is None:
                items.pop()
        return items
    if shape == 'keyed':
        if not isinstance(field_value, dict):
            raise FormatError('not_keyed', field=key, value=field_value, last=count - 1)
        invalid_keys = [
            field_key
            for field_key in field_value
            if field_key not in {str(item_index) for item_index in range(count)}
        ]
        if invalid_keys:
            raise FormatError('keys_not_positions', field=key, keys=invalid_keys, last=count - 1)
        items = [field_value.get(str(item_index)) for item_index in range(count)]
    else:
        if not isinstance(field_value, list):
            raise FormatError('not_a_list', field=key, value=field_value)
        items = list(field_value)
        if shape == 'stack':
            if len(items) > count:
                raise FormatError('too_many', field=key, count=len(items), max_elements=count)
            items += [None] * (count - len(items))
        elif count is None:
            codec.io.write_count(
                STRUCT_CODES_BY_ENCODING[field_definition['count']['prefix']], len(items), field_definition
            )
        elif len(items) != count:
            raise FormatError('wrong_count', field=key, count=len(items), expected=count)
    range_definition = field_definition.get('panel_range')
    if range_definition is not None:
        warn_if_outside_panel_range(
            codec,
            {
                'panel_range': {
                    field_key: range_definition[field_key]
                    for field_key in ('max_elements',)
                    if field_key in range_definition
                }
            },
            list(items),
            project_object,
        )
        inner = {
            field_key: item_value
            for field_key, item_value in range_definition.items()
            if field_key not in ('max_elements', 'positions')
        }
        if inner and 'panel_range' not in item_definition:
            item_definition = dict(item_definition, panel_range=inner)
    storable_range = field_definition.get('storable_range')
    if storable_range is not None:
        codec.validate_storable_range(
            {
                'storable_range': {
                    field_key: storable_range[field_key]
                    for field_key in ('max_elements',)
                    if field_key in storable_range
                }
            },
            list(items),
            project_object,
        )
        inner = {
            field_key: item_value
            for field_key, item_value in storable_range.items()
            if field_key not in ('max_elements', 'positions')
        }
        if inner and 'storable_range' not in item_definition:
            item_definition = dict(item_definition, storable_range=inner)
    for item_index, item_value in enumerate(items):
        process_list_item(
            codec,
            item_definition
            if item_value is not None or shape == 'list'
            else dict(item_definition, panel_range=None, storable_range=None),
            item_value,
            item_index,
        )
    return field_value
