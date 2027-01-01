from ..definitions.catalog import (
    find_releases_writing_versions,
    get_latest_firmware_release,
    is_integer,
)
from ..domain.errors import CapacityError, InvalidValueError
from ..domain.locations import (
    DICTIONARY,
    LIST,
    UNRESOLVED_TRACK_INDEX,
    RecordContext,
    split_location,
)
from ..domain.memory import count_project_events, iter_capacity_faults
from ..domain.project_settings import MEMORY_POOLS
from ..domain.records import RECORD_CLASSES, get_declarations, get_locations
from ..domain.settings import Declaration, WritePolicy
from ..storage import ProjectData
from ..storage.project_data import PROJECT_FILE
from .issues import ValidationIssue


class RecordNode:
    __slots__ = ('location', 'children', 'record_checks', 'list_checks')

    def __init__(self):
        self.location = None
        self.children = {}
        self.record_checks = ()
        self.list_checks = ()

    def add_declarations(self, location, declarations):
        self.location = location
        self.record_checks = select_checks(declarations, 'iter_faults')
        self.list_checks = select_checks(declarations, 'iter_list_faults')


def select_checks(declarations, method):
    return tuple(
        getattr(declaration, method)
        for declaration in declarations
        if getattr(type(declaration), method) is not getattr(Declaration, method)
        and declaration.write_policy is WritePolicy.VALIDATE
    )


def build_record_tree():
    files = {}
    for record_class in RECORD_CLASSES:
        declarations = get_declarations(record_class)
        for location in get_locations(record_class):
            file_name, parts = split_location(location)
            node = files.setdefault(file_name, RecordNode())
            for part in parts:
                node = node.children.setdefault(part, RecordNode())
            node.add_declarations(location, declarations)
    return files


RECORD_TREE = build_record_tree()


def join_path(path, key):
    return f'{path}.{key}' if ' ' in path else f'{path} {key}'


def iter_record_issues(node, record, path, context):
    context.path = path
    if isinstance(record, dict):
        for check in node.record_checks:
            for key, message in check(record, context):
                yield ValidationIssue(join_path(path, key), message)
        if node.children:
            context.enclosing = {**context.enclosing, node.location: (record, path)}
    if node.children:
        yield from iter_nested_issues(node, record, path, context)


def iter_nested_issues(node, value, path, context):
    enclosing = context.enclosing
    for (name, brackets), child in node.children.items():
        inner = value.get(name) if name and isinstance(value, dict) else value
        inner_path = join_path(path, name) if name else path
        if brackets == LIST:
            if isinstance(inner, list):
                yield from iter_list_issues(child, inner, inner_path, context)
        elif brackets == DICTIONARY:
            if isinstance(inner, dict):
                yield from iter_item_issues(child, inner.items(), inner_path, context)
        elif isinstance(inner, dict):
            yield from iter_record_issues(child, inner, inner_path, context)
        context.enclosing = enclosing


def iter_list_issues(node, records, path, context):
    context.path = path
    for check in node.list_checks:
        for key, message in check(records, context):
            yield ValidationIssue(f'{path}.{key}', message)
    yield from iter_item_issues(node, enumerate(records), path, context)


def iter_item_issues(node, items, path, context):
    enclosing, track_index = context.enclosing, context.track_index
    for key, record in items:
        if track_index is UNRESOLVED_TRACK_INDEX:
            context.track_index = find_track_index(record, key, path)
        context.index = key
        yield from iter_record_issues(node, record, f'{path}.{key}', context)
        context.enclosing, context.track_index = enclosing, track_index


def find_track_index(record, index, path):
    if path.startswith(PROJECT_FILE):
        return index
    track = record.get('track') if isinstance(record, dict) else None
    return track if is_integer(track) else None


def get_effect_definitions(format_definition, versions):
    releases = []
    if versions and isinstance(versions.get('effects', {}), dict):
        releases = find_releases_writing_versions(format_definition, versions)
    release = releases[-1] if releases else get_latest_firmware_release(format_definition)
    return format_definition['releases'][release]


def iter_encoding_issues(format_definition, files, versions=None, report_warning=None, corrections=None):
    context = RecordContext(files, get_effect_definitions(format_definition, versions), report_warning, corrections)
    for file_name, node in RECORD_TREE.items():
        if isinstance(files.get(file_name), dict):
            for issue in iter_record_issues(node, files[file_name], file_name, context):
                yield issue, InvalidValueError
            context.enclosing, context.track_index = {}, UNRESOLVED_TRACK_INDEX
    counts = count_project_events(ProjectData(files))
    for pool, message in iter_capacity_faults(MEMORY_POOLS, counts):
        yield ValidationIssue(pool, message), CapacityError
