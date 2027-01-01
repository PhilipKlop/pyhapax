from ..hapaxformat.binary import validate_file_entry
from ..hapaxformat import FormatError, is_integer, list_project_filenames


def validate_schema_version(format_definition, document):
    if not isinstance(document, dict) or document.get('format') != format_definition['files']['format']:
        raise FormatError(
            'not_project_format',
            found=document.get('format') if isinstance(document, dict) else None,
            expected=format_definition['files']['format'],
        )
    schema = format_definition['files']
    readable = sorted(migration['from_version'] for migration in schema['schema_migrations'])
    readable.append(schema['format_version'])
    json_schema_version = document.get('format_version')
    if not is_integer(json_schema_version) or json_schema_version not in readable:
        raise FormatError('unknown_format_version', version=json_schema_version, readable=readable)
    return json_schema_version


def validate_project_files(format_definition, document):
    if set(document) != {'format', 'format_version', 'files'}:
        raise FormatError('not_project_text', keys=list(document))
    if not isinstance(document['files'], dict):
        raise FormatError('files_not_an_object', value=document['files'])
    unknown = [name for name in document['files'] if name not in list_project_filenames(format_definition)]
    if unknown:
        raise FormatError('unknown_files', files=unknown, known=list_project_filenames(format_definition))
    for name, entry in document['files'].items():
        validate_file_entry(name, entry)
    return document
