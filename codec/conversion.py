import copy
import json
import os

from ..compatibility.issues import ValidationIssue
from ..compatibility.validation import iter_encoding_issues
from ..definitions import FORMAT_DEFINITION
from ..definitions import get_table as get_table
from ..domain.errors import CapacityError, InvalidValueError
from . import hapaxformat, jsonformat
from .errors import CodecError
from .hapaxformat import FormatError
from .hapaxformat.binary import validate_file_entry
from .hapaxformat.diagnostics import (
    format_error,
    format_error_message,
    format_range_warning,
)

PROJECT_FILENAMES = hapaxformat.list_project_filenames(FORMAT_DEFINITION)


def find_compatible_firmware_releases(document):
    return hapaxformat.find_compatible_firmware_releases(FORMAT_DEFINITION, document)


def decode_project_file(name, data):
    return hapaxformat.decode_project_file(FORMAT_DEFINITION, name, data)


def encode_project_file(name, entry, report_warning=None):
    validate_file_entry(name, entry)
    return _encode_entries({name: entry}, report_warning)[name]


def get_latest_object_versions():
    return hapaxformat.get_latest_object_versions(FORMAT_DEFINITION)


def build_project_document(files):
    return jsonformat.build_project_document(FORMAT_DEFINITION, files)


def upgrade_json_schema(document):
    return jsonformat.upgrade_json_schema(FORMAT_DEFINITION, document)


def upgrade_project_versions(format_definition, project):
    project = jsonformat.upgrade_json_schema(format_definition, project)
    upgraded_files = {}
    for name, entry in project['files'].items():
        content = jsonformat.convert_project_values(format_definition, entry['content'], to_panel_values=True)
        try:
            upgraded_files[name] = hapaxformat.upgrade_project_file(format_definition, name, dict(entry, content=content))
        except FormatError as error:
            if error.location:
                raise InvalidValueError(format_error(error, entry)) from error
            raise
    return jsonformat.build_project_document(format_definition, upgraded_files)


def upgrade_and_normalize_project(project, settings=None):
    project = upgrade_project_versions(FORMAT_DEFINITION, project)
    hapaxformat.apply_project_load_rules(
        FORMAT_DEFINITION, {name: entry['content'] for name, entry in project['files'].items()}, settings
    )
    encoded = encode_project_files(project)
    return build_project_document({name: decode_project_file(name, data) for name, data in encoded.items()})


def iter_differences(left_value, right_value, path=''):
    if isinstance(left_value, dict) and isinstance(right_value, dict):
        for key in list(left_value) + [field_key for field_key in right_value if field_key not in left_value]:
            yield from iter_differences(
                left_value.get(key), right_value.get(key), '%s.%s' % (path, key) if path else key
            )
    elif isinstance(left_value, list) and isinstance(right_value, list) and len(left_value) == len(right_value):
        for item_index, (previous_value, new_value) in enumerate(zip(left_value, right_value)):
            yield from iter_differences(previous_value, new_value, '%s[%d]' % (path, item_index))
    elif left_value != right_value:
        yield path, left_value, right_value


def list_project_paths(folder):
    if not os.path.isdir(folder):
        if not os.path.exists(folder):
            raise CodecError(f'Project folder {folder} does not exist')
        raise CodecError('%s is not a folder' % folder)
    paths = [
        os.path.join(folder, name) for name in PROJECT_FILENAMES if os.path.exists(os.path.join(folder, name))
    ]
    if not paths:
        raise CodecError('No Hapax project files found in %s. Expected at least one of %s' % (folder, ', '.join(PROJECT_FILENAMES)))
    return paths


def read_project_json(path):
    return upgrade_json_schema(jsonformat.load_json(path))


def encode_project_files(project, report_warning=None):
    return _encode_entries(upgrade_json_schema(project)['files'], report_warning)


def _iter_document_issues(entries, report_warning, corrections=None):
    files = {name: entry['content'] for name, entry in entries.items()}
    versions = entries.get('project.dat', {}).get('versions')
    return iter_encoding_issues(FORMAT_DEFINITION, files, versions, report_warning, corrections)


def _apply_corrections(entries, corrections):
    corrected = dict(entries)
    for path, value in corrections:
        name, _, keys = path.partition(' ')
        if corrected[name] is entries[name]:
            corrected[name] = dict(entries[name], content=copy.deepcopy(entries[name]['content']))
        holder = corrected[name]['content']
        *parents, last = keys.split('.')
        for key in parents:
            holder = holder[int(key) if isinstance(holder, list) else key]
        holder[last] = value
    return corrected


def _encode_entry(name, entry, report_warning):
    warnings = [] if report_warning is not None else None
    data = hapaxformat.encode_project_file(FORMAT_DEFINITION, name, entry, warnings)
    if warnings:
        for warning in warnings:
            report_warning(format_range_warning(name, entry, warning))
    return data


def _encode_entries(entries, report_warning=None):
    corrections = []
    for issue, error_type in _iter_document_issues(entries, report_warning, corrections):
        raise error_type(str(issue))

    encoded_files = {}
    for name, entry in _apply_corrections(entries, corrections).items():
        try:
            encoded_files[name] = _encode_entry(name, entry, report_warning)
        except FormatError as error:
            raise InvalidValueError(format_error(error, entry)) from error
    return encoded_files


def verify_project_round_trip(folder):
    originals = {}
    for path in list_project_paths(folder):
        with open(path, 'rb') as project_file:
            originals[os.path.basename(path)] = project_file.read()
    entries = {name: decode_project_file(name, data) for name, data in originals.items()}
    text = jsonformat.format_json(build_project_document(entries))
    encoded = encode_project_files(json.loads(text))
    return {os.path.join(folder, name): encoded[name] == data for name, data in originals.items()}


def does_file_round_trip_exactly(path):
    name = os.path.basename(path)
    if name not in PROJECT_FILENAMES:
        raise CodecError('Unknown project file %s. Expected one of %s' % (path, ', '.join(PROJECT_FILENAMES)))
    with open(path, 'rb') as project_file:
        data = project_file.read()
    project_json_text = jsonformat.format_json(build_project_document({name: decode_project_file(name, data)}))
    return encode_project_file(name, upgrade_json_schema(json.loads(project_json_text))['files'][name]) == data


def decode_project_folder(folder):
    files = {}
    for path in list_project_paths(folder):
        name = os.path.basename(path)
        with open(path, 'rb') as project_file:
            try:
                files[name] = decode_project_file(name, project_file.read())
            except FormatError as error:
                raise CodecError('%s: %s' % (path, format_error(error)))
    return files


def decode_project(folder):
    return build_project_document(decode_project_folder(folder))


def write_project_files(folder, project, report_warning=None):
    write_encoded_files(folder, encode_project_files(project, report_warning))


def write_encoded_files(folder, encoded_files):
    os.makedirs(folder, exist_ok=True)
    for name, content in encoded_files.items():
        with open(os.path.join(folder, name), 'wb') as project_file:
            project_file.write(content)


def create_default_files():
    return {
        file_name: copy.deepcopy(file_entry['content'])
        for file_name, file_entry in FORMAT_DEFINITION['new-project']['files'].items()
    }


def encode_destination(destination):
    return hapaxformat.encode_destination(
        FORMAT_DEFINITION, destination, get_table('DESTINATION_TYPES')
    )


def import_project_document(document, files):
    upgraded = upgrade_project_versions(FORMAT_DEFINITION, document)
    for name, entry in upgraded['files'].items():
        files[name] = entry['content']


def apply_load_rules(files, pattern_trigger):
    hapaxformat.apply_project_load_rules(FORMAT_DEFINITION, files, {'PATTERN TRIG': pattern_trigger})


def _build_current_version_entries(files):
    versions = get_latest_object_versions()
    return {name: {'versions': versions, 'content': files.get(name)} for name in PROJECT_FILENAMES}


def validate_project(files, report_warning=None):
    entries = _build_current_version_entries(files)
    problems = list(_iter_document_issues(entries, report_warning))
    issues = [issue for issue, _ in problems]
    if any(error_type is CapacityError for _, error_type in problems):
        return tuple(issues)

    for name, entry in entries.items():
        try:
            _encode_entry(name, entry, report_warning)
        except FormatError as error:
            location = error.location or {'path': []}
            path = ' '.join((name, '.'.join(map(str, location['path'])))).rstrip()
            issues.append(ValidationIssue(path, format_error_message(error, entry)))
    return tuple(issues)


def encode_latest_project_files(files, report_warning=None):
    return _encode_entries(_build_current_version_entries(files), report_warning)


def export_project_document(files):
    encoded = encode_latest_project_files(files)
    return build_project_document({name: decode_project_file(name, data) for name, data in encoded.items()})


def save_project_files(folder, files, report_warning=None):
    write_encoded_files(folder, encode_latest_project_files(files, report_warning))
