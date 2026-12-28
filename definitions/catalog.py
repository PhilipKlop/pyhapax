import functools
import json
import os
from typing import Any, TypeGuard

DESCRIPTION_FILES = ('files', 'objects', 'tables', 'steps', 'load', 'refusals', 'new-project')
EFFECT_KEY_PREFIX = 'effect '
EVERY_EFFECT = 'every_effect'
LATEST_VERSION_KEY = 'latest'


def read_format_definition(format_folder, releases_folder):
    format_definition = {}
    for name in DESCRIPTION_FILES:
        with open(os.path.join(format_folder, name + '.json')) as definition_file:
            format_definition[name] = json.load(definition_file)
    format_definition['releases'] = {}
    for file_name in os.listdir(releases_folder):
        if file_name.endswith('.json'):
            with open(os.path.join(releases_folder, file_name)) as definition_file:
                format_definition['releases'][file_name[: -len('.json')]] = json.load(definition_file)
    return format_definition


def get_release_sort_key(name):
    return [int(part) for part in name.split('.')]


def list_firmware_releases(format_definition):
    return sorted(format_definition['releases'], key=get_release_sort_key)


def get_latest_firmware_release(format_definition):
    return list_firmware_releases(format_definition)[-1]


def get_written_object_versions(format_definition, firmware_release):
    versions_by_type = dict(format_definition['releases'][firmware_release]['written_object_versions'])
    for effect, object_version in versions_by_type.pop('effects', {}).items():
        versions_by_type[EFFECT_KEY_PREFIX + effect] = object_version
    return versions_by_type


def find_releases_writing_object_version(format_definition, object_type, object_version):
    return [
        release_name
        for release_name in list_firmware_releases(format_definition)
        if get_written_object_versions(format_definition, release_name).get(object_type) == object_version
    ]


def get_latest_object_version(format_definition, object_type):
    return get_written_object_versions(format_definition, get_latest_firmware_release(format_definition)).get(
        object_type
    )


def get_latest_object_versions(format_definition):
    latest_object_versions = {
        type_name: type_version
        for type_name, type_version in get_written_object_versions(
            format_definition, get_latest_firmware_release(format_definition)
        ).items()
        if not type_name.startswith(EFFECT_KEY_PREFIX)
    }
    latest_object_versions['effects'] = {
        type_name[len(EFFECT_KEY_PREFIX) :]: type_version
        for type_name, type_version in get_written_object_versions(
            format_definition, get_latest_firmware_release(format_definition)
        ).items()
        if type_name.startswith(EFFECT_KEY_PREFIX)
    }
    return latest_object_versions


def list_known_object_versions(format_definition, object_type):
    if object_type.startswith(EFFECT_KEY_PREFIX):
        return sorted(
            {
                get_written_object_versions(format_definition, release_name)[object_type]
                for release_name in list_firmware_releases(format_definition)
                if object_type in get_written_object_versions(format_definition, release_name)
            }
        )
    return list(format_definition['objects']['objects'][object_type]['versions'])


def select_writer_release(format_definition, object_type, object_version):
    matching_releases = find_releases_writing_object_version(format_definition, object_type, object_version)
    if not matching_releases:
        earlier_versions = sorted(
            {
                get_written_object_versions(format_definition, release_name)[object_type]
                for release_name in list_firmware_releases(format_definition)
                if object_type in get_written_object_versions(format_definition, release_name)
                and get_written_object_versions(format_definition, release_name)[object_type] <= object_version
            }
        )
        matching_releases = (
            find_releases_writing_object_version(format_definition, object_type, earlier_versions[-1])
            if earlier_versions
            else []
        )
    return matching_releases[-1] if matching_releases else None


def flatten_object_versions(object_versions):
    flattened_versions = {
        type_name: type_version for type_name, type_version in object_versions.items() if type_name != 'effects'
    }
    flattened_versions.update(
        {
            EFFECT_KEY_PREFIX + effect: object_version
            for effect, object_version in object_versions.get('effects', {}).items()
        }
    )
    return flattened_versions


def find_compatible_firmware_releases(format_definition, project):
    required_versions = [
        pair
        for entry in project['files'].values()
        for pair in flatten_object_versions(entry['versions']).items()
    ]
    return [
        release_name
        for release_name in list_firmware_releases(format_definition)
        if all(
            get_written_object_versions(format_definition, release_name).get(type_name) == type_version
            for type_name, type_version in required_versions
        )
    ]


def get_table(format_definition, name):
    return format_definition['tables'].get(name)


def get_release_table(format_definition, object_type, object_version, name):
    source = select_writer_release(format_definition, object_type, object_version)
    if source is not None:
        release_definition = format_definition['releases'][source]
        if name in release_definition.get('tables', {}):
            return release_definition['tables'][name]
        if name in release_definition.get('table_overrides', {}):
            return release_definition['table_overrides'][name]
    return get_table(format_definition, name)


def get_effect_parameter_count(format_definition, effect, object_version):
    for name in reversed(
        find_releases_writing_object_version(format_definition, EFFECT_KEY_PREFIX + effect, object_version)
    ):
        parameters = format_definition['releases'][name].get('effect_parameter_counts', {})
        if effect in parameters:
            return parameters[effect]
    return None


def list_layout_keys(format_definition, object_type, object_version):
    field_keys = set()

    def collect_field_keys(entries):
        for field_definition in entries:
            if 'key' in field_definition:
                field_keys.add(field_definition['key'])
            if 'tag' in field_definition:
                field_keys.add('tag ' + field_definition['tag'])
            if 'effect_version' in field_definition:
                field_keys.add('effect_version')
            collect_field_keys(iter_sibling_fields(field_definition))
            for case in field_definition.get('cases', {}).values():
                collect_field_keys(case)
            collect_field_keys(field_definition.get('default', []))
            collect_field_keys(field_definition.get('each', []))
            for inner in (field_definition.get('optional'), field_definition.get('list')):
                if isinstance(inner, dict):
                    collect_field_keys([inner])
            if 'struct' in field_definition or 'fields' in field_definition:
                collect_field_keys(get_nested_entries(format_definition, field_definition))

    collect_field_keys(format_definition['objects']['objects'][object_type]['versions'][object_version])
    return field_keys


def get_nested_entries(format_definition, field_definition):
    if 'struct' in field_definition:
        return format_definition['objects']['structs'][field_definition['struct']]
    return field_definition['fields']


def iter_sibling_fields(field_definition):
    return field_definition.get('bits', []) + (
        [field_definition['flag_list']] if 'flag_list' in field_definition else []
    )


def iter_nested_entries(entries):
    for field_definition in entries:
        yield field_definition
        yield from iter_sibling_fields(field_definition)
        for case in list(field_definition.get('cases', {}).values()) + [field_definition.get('default', [])]:
            yield from iter_nested_entries(case)
        inner = field_definition.get('optional')
        if isinstance(inner, dict) and 'fields' in inner:
            yield from iter_nested_entries(inner['fields'])


def get_type_entries(format_definition, owner, object_version=None):
    entries = list(format_definition['objects']['structs'].get(owner, []))
    if owner in format_definition['objects']['objects']:
        entries += format_definition['objects']['objects'][owner]['versions'][
            object_version or get_latest_object_version(format_definition, owner)
        ]
    return entries


def list_anonymous_list_fields(entries):
    return [
        list_field
        for field_definition in entries
        if 'key' not in field_definition
        and isinstance(field_definition.get('list'), dict)
        and 'fields' in field_definition['list']
        for list_field in field_definition['list']['fields']
    ]


def find_field_definition(format_definition, owner, path, object_version=None):
    entries = get_type_entries(format_definition, owner, object_version)
    if not path:
        return next(
            (
                field_definition
                for field_definition in entries
                if 'key' not in field_definition and not set(field_definition) & {'const', 'tag', 'switch'}
            ),
            None,
        )
    for path_index, key in enumerate(path):
        matching_entries = [
            field_definition
            for field_definition in iter_nested_entries(entries)
            if field_definition.get('key') == key
        ]
        if not matching_entries:
            matching_entries = [
                field_definition
                for field_definition in iter_nested_entries(list_anonymous_list_fields(entries))
                if field_definition.get('key') == key
            ]
        if not matching_entries:
            return None
        if path_index == len(path) - 1:
            plain = [
                field_definition for field_definition in matching_entries if 'each' not in field_definition
            ]
            return (plain or matching_entries)[0]
        entries = []
        for field_definition in matching_entries:
            inner = field_definition.get('list')
            entries += field_definition.get('each', []) + (
                inner['fields'] if isinstance(inner, dict) and 'fields' in inner else []
            )
    return None


def get_field_panel_range(format_definition, owner, path, object_version=None):
    field_definition = find_field_definition(format_definition, owner, path, object_version)
    return field_definition.get('panel_range') if field_definition else None


def get_default_field_value(format_definition, owner, path, object_version=None):
    field_definition = find_field_definition(format_definition, owner, path, object_version)
    return field_definition.get('initial_value') if field_definition else None


def is_number(value: Any) -> TypeGuard[int | float]:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def is_integer(value: Any) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def get_name_for_code(code, names):
    code = read_stored_number(code)
    if names is None:
        return code
    if isinstance(names, dict):
        return names.get(str(code), code)
    return names[code] if is_integer(code) and 0 <= code < len(names) else code


def find_code_for_name(value, names):
    if isinstance(names, dict):
        for code in sorted(names, key=int):
            if names[code] == value:
                return int(code)
        return None
    return names.index(value) if value in names else None


STORED_CODE_KEY = 'stored'


def is_stored_code(value):
    return isinstance(value, dict) and set(value) == {STORED_CODE_KEY}


def read_stored_number(value):
    return value[STORED_CODE_KEY] if is_stored_code(value) else value


def rejects_unnamed_code(field, code, names):
    rule = field.get('unnamed_code_rejection')
    return bool(rule and code >= rule.get('from', 0) and not has_code_name(code, names))


def get_stored_code(value, names):
    if is_stored_code(value):
        return read_stored_number(value)
    code = find_code_for_name(value, names)
    if code is None and not isinstance(value, str):
        return None if has_code_name(value, names) and any(map(is_number, list_names(names))) else value
    return code


def has_code_name(code, names):
    if names is None:
        return False
    if isinstance(names, dict):
        return str(code) in names
    return is_integer(code) and 0 <= code < len(names)


def list_names(names):
    return [name for name in (names.values() if isinstance(names, dict) else names)]


ZOOM_PADS = {'/': lambda zoom_factor: 1 / zoom_factor, 'X': lambda zoom_factor: zoom_factor}


def calculate_pads_per_sixteenth_note(zoom):
    if isinstance(zoom, str) and zoom[0] in ZOOM_PADS:
        return ZOOM_PADS[zoom[0]](float(zoom[1:]))
    if isinstance(zoom, str) and '/' in zoom:
        numerator, denominator = zoom.split('/')
        return float(numerator) / float(denominator)
    return None


def find_releases_writing_versions(format_definition, object_versions):
    required_versions = flatten_object_versions(object_versions).items()
    return [
        release_name
        for release_name in list_firmware_releases(format_definition)
        if all(
            get_written_object_versions(format_definition, release_name).get(type_name) == type_version
            for type_name, type_version in required_versions
        )
    ]


def parse_path(path):
    tokens = []
    for part in path.split('.'):
        name, _, rest = part.partition('[')
        if name:
            tokens.append(name)
        while rest:
            index, _, rest = rest.partition(']')
            tokens.append('*' if index == '*' else int(index))
            rest = rest[1:] if rest.startswith('[') else rest
    return tokens


_read_cached_definition = functools.cache(read_format_definition)


def get_cached_format_definition(format_folder, releases_folder):
    return _read_cached_definition(os.path.abspath(format_folder), os.path.abspath(releases_folder))


def get_default_format_definition():
    package_directory = os.path.dirname(__file__)
    return get_cached_format_definition(
        package_directory, os.path.join(package_directory, 'releases')
    )
