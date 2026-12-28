import copy

from ..hapaxformat import decode_project_file, encode_project_file
from ..hapaxformat.upgrades import apply_migration_operation
from .serialization import build_project_document
from .validation import validate_project_files, validate_schema_version


def upgrade_json_schema(format_definition, document):
    json_schema_version = validate_schema_version(format_definition, document)
    validate_project_files(format_definition, document)
    if json_schema_version < format_definition['files']['format_version']:
        migrations_by_schema_version = {
            migration['from_version']: migration for migration in format_definition['files']['schema_migrations']
        }
        document = copy.deepcopy(document)
        while json_schema_version < format_definition['files']['format_version']:
            for operation in migrations_by_schema_version[json_schema_version]['operations']:
                apply_migration_operation(format_definition, operation, document, {}, None)
            json_schema_version += 1
        document = build_project_document(
            format_definition,
            {
                name: decode_project_file(
                    format_definition, name, encode_project_file(format_definition, name, entry)
                )
                for name, entry in document['files'].items()
            },
        )
    return document
