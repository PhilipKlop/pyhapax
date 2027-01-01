from ..errors import FormatError
from .streams import BinaryReader, BinaryWriter
from .traversal import ProjectCodec
from .version_tags import reject_unknown_versions


def list_project_filenames(format_definition):
    return list(format_definition['files']['project_files'])


def get_file_object_type(format_definition, name):
    return format_definition['files']['project_files'][name]['root_object_type']


def decode_project_file(format_definition, name, data, source=None):
    reader = source or BinaryReader(data)
    codec = ProjectCodec(format_definition, reader)
    content = {}
    codec.process_object(get_file_object_type(format_definition, name), content)
    return {'versions': codec.object_versions, 'content': content}


def decode_object(format_definition, object_type, data):
    reader = BinaryReader(data)
    codec = ProjectCodec(format_definition, reader)
    decoded_object = codec.process_value({'object': object_type}, None, None)
    reader.finish()
    return {'versions': codec.object_versions, 'content': decoded_object}


def validate_file_entry(name, entry):
    if not isinstance(entry, dict):
        raise FormatError('not_an_object', value=entry).with_location(name, [])
    if set(entry) != {'versions', 'content'}:
        raise FormatError('file_entry_invalid', keys=list(entry)).with_location(name, [])
    for key in ('versions', 'content'):
        if not isinstance(entry[key], dict):
            raise FormatError('not_an_object', value=entry[key]).with_location(name, [key])


def encode_project_file(format_definition, name, entry, warnings=None):
    validate_file_entry(name, entry)
    writer = BinaryWriter()
    codec = ProjectCodec(format_definition, writer, entry['versions'])
    codec.warnings = warnings
    try:
        reject_unknown_versions(format_definition, name, entry['versions'])
        codec.process_object(get_file_object_type(format_definition, name), entry['content'])
    except FormatError as error:
        raise error.with_location(name, codec.path)
    except (TypeError, AttributeError, KeyError, ValueError, OverflowError) as error:
        raise codec.describe_wrong_type(entry['content']).with_location(name, codec.path) from error
    return bytes(writer.encoded_bytes)
