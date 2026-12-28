from ..errors import HapaxError as HapaxError
from .errors import CodecError as CodecError
from .hapaxformat import FormatError
from .hapaxformat.diagnostics import format_error
from .jsonformat import format_json, write_project_json
from .conversion import (
    FORMAT_DEFINITION,
    PROJECT_FILENAMES,
    build_project_document,
    create_default_files,
    decode_project,
    decode_project_file,
    decode_project_folder,
    does_file_round_trip_exactly,
    encode_destination,
    encode_project_file,
    encode_project_files,
    find_compatible_firmware_releases,
    get_latest_object_versions,
    get_table,
    iter_differences,
    list_project_paths,
    read_project_json,
    upgrade_and_normalize_project,
    upgrade_json_schema,
    upgrade_project_versions,
    verify_project_round_trip,
    write_project_files,
)
