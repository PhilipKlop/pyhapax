from ...definitions.catalog import (
    find_field_definition,
    find_releases_writing_versions,
    get_name_for_code,
    get_nested_entries,
    get_release_table,
    get_table,
)
from ..errors import FormatError
from .destinations import process_destination
from .lists import process_list
from .numbers import get_panel_pitch, process_number
from .packed_fields import (
    join_field_codes,
    process_bit_fields,
    process_flagged_list,
    split_joined_codes,
)
from .ports import process_input, process_lane_input, process_port
from .ranges import (
    resolve_quantity,
    use_setting_range,
    validate_storable_range,
    warn_if_outside_panel_range,
)
from .streams import STRUCT_CODES_BY_ENCODING, ObjectVisitor
from .version_tags import process_effect_version, process_object_tag


def describe_value_type(field_definition):
    definition = field_definition or {}
    if 'names' in definition:
        return 'name_or_number'
    if definition.get('encoding') in STRUCT_CODES_BY_ENCODING:
        return 'number'
    if definition.get('encoding') == 'text':
        return 'text'
    return 'list' if 'list' in definition or definition.get('encoding') == 'bytes' else 'object'


class ProjectCodec:
    def __init__(self, format_definition, io, object_versions=None):
        self.format_definition = format_definition
        self.io = io
        self.object_versions = {} if io.reading else object_versions
        self.object_stack = []
        self.list_indices = []
        self.field_codes_by_object_id = {}
        self.path = []
        self.compatible_releases = []
        self.warnings = None
        self.known_keys_by_object_id = {}
        self.objects_pending_validation = []
        self.split_codes_by_object_id = {}

    def process_object(self, object_type, content):
        if not self.io.reading and not isinstance(self.io, ObjectVisitor):
            self.compatible_releases = find_releases_writing_versions(
                self.format_definition, self.object_versions
            )
        self.process_object_entry({'object': object_type, 'inline': True}, content)
        self.queue_object_for_validation(content)
        self.reject_unknown_fields()
        self.io.finish()

    def register_known_fields(self, project_object, *keys):
        self.known_keys_by_object_id.setdefault(id(project_object), {}).update(dict.fromkeys(keys))

    def queue_object_for_validation(self, project_object):
        if (
            not self.io.reading
            and not isinstance(self.io, ObjectVisitor)
            and isinstance(project_object, dict)
        ):
            self.objects_pending_validation.append((project_object, list(self.path)))

    def reject_unknown_fields(self):
        for project_object, path in self.objects_pending_validation:
            fields = self.known_keys_by_object_id.get(id(project_object), {})
            for key in project_object:
                if key not in fields:
                    self.path = path
                    raise FormatError('unknown_field', field=key, known=list(fields))

    def resolve_quantity(self, name, firmware_release, holder):
        return resolve_quantity(self, name, firmware_release, holder)

    def validate_storable_range(self, field_definition, field_value, holder):
        return validate_storable_range(self, field_definition, field_value, holder)

    def get_current_object(self):
        return self.object_stack[-1] if self.object_stack else (None, None, None)

    def describe_wrong_type(self, content):
        object_type, object_version, _ = self.get_current_object()
        keys = [part for part in self.path if isinstance(part, str)]
        field_definition = find_field_definition(
            self.format_definition, object_type, tuple(keys[-1:]), object_version
        )
        value = content
        for part in self.path:
            value = value[str(part) if isinstance(value, dict) else part]
        return FormatError('wrong_value_type', value=value, expected=describe_value_type(field_definition))

    def resolve_names(self, specification):
        if specification is None:
            return None
        if isinstance(specification, dict):
            object_type, object_version, _ = self.get_current_object()
            return get_release_table(
                self.format_definition, object_type, object_version, specification['release']
            )
        return get_table(self.format_definition, specification)

    def get_field_code(self, project_object, reference):
        if isinstance(reference, dict):
            for object_type, _, ancestor in reversed(self.object_stack):
                if object_type == reference['in']:
                    return self.field_codes_by_object_id[id(ancestor)][reference['field']]
            raise FormatError('no_enclosing_object', object=reference['in'])
        return self.field_codes_by_object_id[id(project_object)][reference]

    def process_entries(self, entries, project_object):
        for field_definition in entries:
            self.process_entry(field_definition, project_object)

    def process_object_entries(self, entries, target):
        joins = [field_definition for field_definition in entries if 'joined' in field_definition]
        if joins and not self.io.reading and isinstance(target, dict):
            self.split_codes_by_object_id[id(target)] = split_joined_codes(self, joins, target)
        self.process_entries(entries, target)
        if joins and self.io.reading:
            join_field_codes(self, joins, target)
        self.split_codes_by_object_id.pop(id(target), None)

    def process_entry(self, field_definition, project_object):
        if 'const' in field_definition:
            self.io.process_constant(
                self.list_indices[-1]
                if field_definition['const'] == 'position'
                else field_definition['const'],
                field_definition,
            )
        elif 'tag' in field_definition:
            process_object_tag(self, field_definition['tag'])
        elif 'switch' in field_definition:
            code, _ = self.get_field_code(project_object, field_definition['switch'])
            self.process_entries(
                field_definition['cases'].get(str(code), field_definition.get('default', [])), project_object
            )
        elif 'each' in field_definition:
            items = project_object.get(field_definition['key']) if isinstance(project_object, dict) else None
            if not isinstance(items, list):
                raise FormatError('not_a_list', field=field_definition['key'], value=items)
            self.register_known_fields(project_object, field_definition['key'])
            self.path.append(field_definition['key'])
            for position, item in enumerate(items):
                self.path.append(position)
                self.process_entries(field_definition['each'], self.require_object(item))
                self.path.pop()
            self.path.pop()
        elif 'effect_version' in field_definition:
            code, names = self.get_field_code(project_object, field_definition['effect_version'])
            process_effect_version(self, get_name_for_code(code, names))
        elif field_definition.get('inline'):
            if 'object' in field_definition:
                self.process_object_entry(field_definition, project_object)
            else:
                self.process_entries(
                    get_nested_entries(self.format_definition, field_definition), project_object
                )
        elif field_definition.get('encoding') == 'port' and 'key' not in field_definition:
            try:
                process_port(self, field_definition, project_object)
            except FormatError as error:
                use_setting_range(self, error, field_definition, project_object, project_object)
                raise
        elif 'bits' in field_definition:
            process_bit_fields(self, field_definition, project_object)
        else:
            key = field_definition['key']
            if self.io.reading:
                self.path.append(key)
                self.set_field_value(
                    field_definition,
                    project_object,
                    self.process_value(field_definition, None, project_object),
                )
                self.path.pop()
            else:
                joined_codes = self.split_codes_by_object_id.get(id(project_object), {})
                field_value = (
                    joined_codes[key]
                    if key in joined_codes
                    else self.get_field_value(field_definition, project_object)
                )
                self.path.append(key)
                self.process_value(
                    {
                        field_key: attribute_value
                        for field_key, attribute_value in field_definition.items()
                        if field_key != 'panel_range'
                    }
                    if key in joined_codes
                    else field_definition,
                    field_value,
                    project_object,
                )
                self.path.pop()

    def set_field_value(self, field_definition, project_object, value):
        if 'omit_if_equal_to' not in field_definition or value != field_definition['omit_if_equal_to']:
            project_object[field_definition['key']] = value

    def get_field_value(self, field_definition, project_object):
        self.register_known_fields(project_object, field_definition['key'])
        if field_definition['key'] not in project_object and 'omit_if_equal_to' not in field_definition:
            raise FormatError('field_missing', field=field_definition['key'])
        value = project_object.get(field_definition['key'], field_definition.get('omit_if_equal_to'))
        if field_definition['key'] in self.format_definition['files']['boolean_fields']:
            if isinstance(value, list):
                return [int(item) if isinstance(item, bool) else item for item in value]
            if isinstance(value, bool):
                return int(value)
        return get_panel_pitch(self.format_definition, field_definition, value)

    def require_object(self, value):
        if not self.io.reading and not isinstance(value, dict):
            raise FormatError('not_an_object', value=value)
        return value

    def process_object_entry(self, field_definition, project_object):
        object_type = field_definition['object']
        object_definition = self.format_definition['objects']['objects'][object_type]
        object_version = process_object_tag(self, object_type)
        target = project_object if field_definition.get('inline') else ({} if self.io.reading else None)
        self.object_stack.append((object_type, object_version, target))
        entries = object_definition['versions'][object_version]
        if object_definition.get('value'):
            result = self.process_value(entries[0], project_object, None)
        else:
            self.process_object_entries(entries, target)
            result = target
        self.object_stack.pop()
        if isinstance(self.io, ObjectVisitor) and result is not None:
            self.io.visit(
                object_type,
                object_version,
                result,
                list(self.object_stack) + [(object_type, object_version, target)],
            )
        return result

    def process_value(self, field_definition, field_value, project_object):
        try:
            result = self.process_unchecked_value(field_definition, field_value, project_object)
        except FormatError as error:
            use_setting_range(self, error, field_definition, field_value, project_object)
            raise
        if (
            not self.io.reading
            and 'panel_range' in field_definition
            and 'list' not in field_definition
            and field_definition.get('encoding') != 'port'
        ):
            warn_if_outside_panel_range(self, field_definition, field_value, project_object)
        if (
            not self.io.reading
            and ('storable_range' in field_definition or 'earlier_definitions' in field_definition)
            and 'list' not in field_definition
            and field_definition.get('encoding') != 'port'
        ):
            self.validate_storable_range(field_definition, field_value, project_object)
        return result

    def process_unchecked_value(self, field_definition, field_value, project_object):
        if 'flag_list' in field_definition:
            return process_flagged_list(self, field_definition, field_value, project_object)
        if 'encoding' in field_definition:
            value, code, names = self.process_encoded_value(field_definition, field_value)
            if project_object is not None and 'key' in field_definition:
                codes = self.field_codes_by_object_id.setdefault(id(project_object), {})
                codes[field_definition['key']] = (code, names)
                minimum_count_rule = field_definition.get('at_least')
                if minimum_count_rule and code < minimum_count_rule['value']:
                    owner = codes.get('type')
                    raise FormatError(
                        minimum_count_rule['refusal'],
                        field=field_definition['key'],
                        value=code,
                        min_parameter_count=minimum_count_rule['value'],
                        type=get_name_for_code(*owner) if owner else None,
                    )
            return value
        if 'object' in field_definition:
            object_type = field_definition['object']
            object_definition = self.format_definition['objects']['objects'][object_type]
            object_version = process_object_tag(self, object_type)
            entries = object_definition['versions'][object_version]
            if object_definition.get('value'):
                self.object_stack.append((object_type, object_version, None))
                result = self.process_value(entries[0], field_value, None)
                self.object_stack.pop()
            else:
                target = {} if self.io.reading else self.require_object(field_value)
                self.object_stack.append((object_type, object_version, target))
                self.process_object_entries(entries, target)
                self.queue_object_for_validation(target)
                self.object_stack.pop()
                result = target
            if isinstance(self.io, ObjectVisitor) and result is not None:
                self.io.visit(object_type, object_version, result, list(self.object_stack))
            return result
        if 'struct' in field_definition or 'fields' in field_definition:
            target = {} if self.io.reading else self.require_object(field_value)
            self.process_entries(get_nested_entries(self.format_definition, field_definition), target)
            self.queue_object_for_validation(target)
            return target
        if 'optional' in field_definition:
            if self.io.reading:
                return (
                    self.process_value(field_definition['optional'], None, None)
                    if self.io.read_flag(field_definition)
                    else None
                )
            self.io.write_flag(0 if field_value is None else 1, field_definition)
            if field_value is not None:
                self.process_value(field_definition['optional'], field_value, None)
            return field_value
        if 'list' in field_definition:
            return process_list(self, field_definition, field_value, project_object)
        raise FormatError('unknown_entry', entry=field_definition)

    def process_encoded_value(self, field_definition, field_value):
        encoding = field_definition['encoding']
        if encoding in STRUCT_CODES_BY_ENCODING:
            return self.process_number(field_definition, field_value)
        if encoding == 'text':
            if self.io.reading:
                return self.io.read_text(field_definition), None, None
            if not isinstance(field_value, str):
                raise FormatError('not_text', field=field_definition.get('key'), value=field_value)
            self.io.write_text(field_value, field_definition)
            return field_value, None, None
        if encoding == 'bytes':
            byte_count = field_definition['length']
            if self.io.reading:
                return self.io.read_bytes(byte_count, field_definition), None, None
            if not isinstance(field_value, list) or len(field_value) != byte_count:
                raise FormatError(
                    'not_byte_list', field=field_definition.get('key'), length=byte_count, value=field_value
                )
            self.io.write_bytes(field_value, field_definition)
            return field_value, None, None
        if encoding == 'time_signature':
            return self.process_time_signature(field_definition, field_value), None, None
        if encoding == 'id':
            return process_destination(self, field_definition, field_value), None, None
        if encoding == 'input':
            return process_input(self, field_definition, field_value), None, None
        if encoding == 'lane_input':
            return process_lane_input(self, field_definition, field_value), None, None
        raise FormatError('unknown_encoding', encoding=encoding)

    def process_number(self, field_definition, field_value):
        return process_number(self, field_definition, field_value)

    def process_time_signature(self, field_definition, field_value):
        if self.io.reading:
            numerator = self.io.read_number('B', field_definition)
            process_object_tag(self, 'setting')
            return '%d/%d' % (numerator, 1 << self.io.read_number('B', field_definition))
        parts = field_value.split('/') if isinstance(field_value, str) else []
        if len(parts) != 2 or not all(component.isdigit() for component in parts):
            raise FormatError('not_time_signature', field=field_definition['key'], value=field_value)
        numerator, denominator = int(parts[0]), int(parts[1])
        if denominator < 1 or denominator & (denominator - 1) or denominator.bit_length() > 256:
            raise FormatError(
                'denominator_not_power_of_two', field=field_definition['key'], value=field_value
            )
        self.io.write_number('B', numerator, field_definition)
        process_object_tag(self, 'setting')
        self.io.write_number('B', denominator.bit_length() - 1, field_definition)
        return field_value
