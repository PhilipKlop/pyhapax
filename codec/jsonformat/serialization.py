import json

from ..errors import CodecError
from ..hapaxformat import get_table, is_integer

MAX_LINE_WIDTH = 120
INDENTATION = '  '


def contains_only_scalars(json_value):
    values = json_value.values() if isinstance(json_value, dict) else json_value
    return all(not isinstance(item, (dict, list)) for item in values)


def format_json(json_value, indent=0):
    compact_json = json.dumps(json_value, separators=(', ', ': '))
    if (
        not isinstance(json_value, (dict, list))
        or not json_value
        or contains_only_scalars(json_value)
        or len(compact_json) + len(INDENTATION) * indent <= MAX_LINE_WIDTH
    ):
        return compact_json
    nested_indent = INDENTATION * (indent + 1)
    if isinstance(json_value, dict):
        items = [
            '%s%s: %s' % (nested_indent, json.dumps(field_key), format_json(item, indent + 1))
            for field_key, item in json_value.items()
        ]
        return '{\n' + ',\n'.join(items) + '\n' + INDENTATION * indent + '}'
    items = [nested_indent + format_json(item, indent + 1) for item in json_value]
    return '[\n' + ',\n'.join(items) + '\n' + INDENTATION * indent + ']'


def load_json(path):
    with open(path, encoding='utf-8') as project_file:
        try:
            return json.load(project_file)
        except json.JSONDecodeError as error:
            raise CodecError('%s line %d column %d: %s' % (path, error.lineno, error.colno, error.msg))
        except UnicodeDecodeError as error:
            raise CodecError(
                '%s: byte 0x%02x at %d is not UTF-8' % (path, error.object[error.start], error.start)
            )


def write_project_json(path, project):
    with open(path, 'w', encoding='utf-8') as project_file:
        project_file.write(format_json(project) + '\n')


def convert_project_values(format_definition, value, *, to_panel_values=False):
    switch_fields = format_definition['files']['boolean_fields']
    pitch_fields = format_definition['files']['pitch_fields']
    source_table, target_table = ('JSON_NOTE_NAMES', 'PANEL_NOTE_NAMES') if to_panel_values else ('PANEL_NOTE_NAMES', 'JSON_NOTE_NAMES')
    pitch_names_by_input = dict(
        zip(get_table(format_definition, source_table), get_table(format_definition, target_table))
    )

    def convert_value(item, key=None):
        if isinstance(item, dict):
            return {
                field_key: convert_value(nested_value, field_key) for field_key, nested_value in item.items()
            }
        if isinstance(item, list):
            return [convert_value(nested_value, key) for nested_value in item]
        if key in switch_fields:
            if to_panel_values and isinstance(item, bool):
                return int(item)
            if not to_panel_values and is_integer(item) and item in (0, 1):
                return bool(item)
        if key in pitch_fields and isinstance(item, str):
            return pitch_names_by_input.get(item, item)
        return item

    return convert_value(value)


def build_project_document(format_definition, files):
    files = {
        name: dict(entry, content=convert_project_values(format_definition, entry['content']))
        for name, entry in files.items()
    }
    return {
        'format': format_definition['files']['format'],
        'format_version': format_definition['files']['format_version'],
        'files': files,
    }
