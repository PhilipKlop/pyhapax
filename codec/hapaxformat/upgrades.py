import copy
from ..errors import FormatError
from ...definitions.catalog import (
    EFFECT_KEY_PREFIX,
    EVERY_EFFECT,
    LATEST_VERSION_KEY,
    is_integer,
    get_latest_object_version,
    get_latest_firmware_release,
    get_latest_object_versions,
    list_names,
    get_name_for_code,
    find_code_for_name,
    parse_path,
    get_release_table,
    get_table,
)
from .traversal import ProjectCodec
from .streams import ObjectVisitor
from .binary import (
    decode_project_file,
    encode_project_file,
    get_file_object_type,
)


def upgrade_object(format_definition, object_type, object_version, project_object):
    migrations_by_version = group_migrations_by_start_version(format_definition)
    object_versions = {object_type: object_version}
    project_object = copy.deepcopy(project_object)
    while object_version != get_latest_object_version(format_definition, object_type):
        migration = migrations_by_version.get((object_type, object_version))
        if migration is None:
            raise FormatError(
                'no_step',
                file=None,
                object=object_type,
                version=object_version,
                latest=get_latest_object_version(format_definition, object_type),
            )
        for operation in migration['operations']:
            apply_migration_operation(format_definition, operation, project_object, object_versions, migration)
        object_version = migration['to_version']
    return project_object


def find_path_targets(project_object, path, create=False):
    targets = [(None, None, project_object)]
    tokens = parse_path(path)
    for token_index, token in enumerate(tokens):
        is_final_token = token_index == len(tokens) - 1
        next_targets = []
        for _, _, value in targets:
            if token == '*':
                keys = (
                    range(len(value))
                    if isinstance(value, list)
                    else list(value)
                    if isinstance(value, dict)
                    else []
                )
                next_targets += [(value, field_key, value[field_key]) for field_key in keys]
            elif isinstance(value, list) and isinstance(token, int):
                if -len(value) <= token < len(value):
                    next_targets.append((value, token, value[token]))
            elif isinstance(value, dict):
                if token in value or (is_final_token and create):
                    next_targets.append((value, token, value.get(token)))
        targets = next_targets
    return [(holder, key) for holder, key, _ in targets]


def get_path_values(project_object, path):
    targets = find_path_targets(project_object, path)
    return [holder[key] for holder, key in targets]


def get_migration_table(format_definition, specification, migration):
    if isinstance(specification, dict):
        object_version = migration['from_version'] if specification['of'] == 'from' else migration['to_version']
        return get_release_table(format_definition, migration['object_type'], object_version, specification['release'])
    return get_table(format_definition, specification)


def apply_value_operations(format_definition, operations, value, project_object, migration):
    for operation in operations:
        if value is None and 'lookup' not in operation:
            continue
        if 'code' in operation:
            names = get_migration_table(format_definition, operation['code'], migration)
            if isinstance(value, str):
                code = find_code_for_name(value, names)
                if code is None:
                    raise FormatError('not_a_name', field=None, value=value, names=list_names(names))
                value = code
        elif 'name' in operation:
            value = get_name_for_code(
                value, get_migration_table(format_definition, operation['name'], migration)
            )
        elif 'add' in operation:
            value = value + operation['add']
        elif 'and' in operation:
            value = value & operation['and']
        elif 'or' in operation:
            value = value | operation['or']
        elif 'shift_right' in operation:
            value = value >> operation['shift_right']
        elif 'negate' in operation:
            value = -value
        elif 'at_least' in operation:
            value = max(value, operation['at_least'])
        elif 'at_most' in operation:
            value = min(value, operation['at_most'])
        elif 'clamp_to_last_code_of' in operation:
            value = min(
                value,
                len(list_names(get_migration_table(format_definition, operation['clamp_to_last_code_of'], migration)))
                - 1,
            )
        elif 'ranges' in operation:
            for adjustment_range in operation['ranges']:
                if value >= adjustment_range['from'] and (
                    'to' not in adjustment_range or value <= adjustment_range['to']
                ):
                    value = value + adjustment_range['add']
                    break
        elif 'lookup' in operation:
            entries = get_migration_table(format_definition, operation['lookup'], migration)
            if str(value) not in entries:
                raise FormatError(operation['refusal'], code=value, track=project_object['number'])
            value = copy.deepcopy(entries[str(value)])
        elif 'null_if_equal_to_entry' in operation:
            entries = get_migration_table(format_definition, operation['null_if_equal_to_entry'], migration)
            index = project_object[operation['at']]
            if is_integer(index) and 0 <= index < len(entries) and value == entries[index]:
                value = None
        elif 'cut' in operation:
            value = value[: operation['cut']]
        else:
            raise FormatError('unknown_value_operation', operation=operation)
    return value


def are_equal_except(left_value, right_value, ignore):
    if isinstance(left_value, dict) and isinstance(right_value, dict):
        return {
            field_key: field_value for field_key, field_value in left_value.items() if field_key not in ignore
        } == {
            field_key: field_value for field_key, field_value in right_value.items() if field_key not in ignore
        }
    return left_value == right_value


def matches_condition(project_object, condition):
    for path, expected_value in condition.items():
        values = get_path_values(project_object, path)
        if not values or values[0] != expected_value:
            return False
    return True


def find_ancestor_field(ancestors, reference):
    for object_type, _, ancestor in reversed(ancestors):
        if object_type == reference['in'] and isinstance(ancestor, dict):
            return ancestor.get(reference['field'])
    return None


def set_path_values(project_object, path, value):
    targets = find_path_targets(project_object, path, create=True)
    if not targets and '*' not in path:
        raise FormatError('path_missing', path=path)
    for holder, key in targets:
        holder[key] = copy.deepcopy(value)


def remove_path_values(project_object, path):
    for holder, key in find_path_targets(project_object, path):
        del holder[key]


def expand_template(template, entry):
    if isinstance(template, dict):
        if set(template) == {'entry'}:
            return entry[template['entry']]
        return {field_key: expand_template(field_value, entry) for field_key, field_value in template.items()}
    if isinstance(template, list):
        return [expand_template(field_value, entry) for field_value in template]
    return template


def apply_migration_operation(
    format_definition, operation, project_object, object_versions, migration, ancestors=()
):
    targets = get_path_values(project_object, operation['at']) if 'at' in operation else [project_object]
    for target in targets:
        if 'when' in operation and not matches_condition(target, operation['when']):
            continue
        apply_migration_to_target(format_definition, operation, target, object_versions, migration, ancestors)


def apply_migration_to_target(
    format_definition, operation, project_object, object_versions, migration, ancestors
):
    operation_name = operation['operation']
    if operation_name == 'set':
        set_path_values(project_object, operation['key'], operation['value'])
    elif operation_name == 'remove':
        remove_path_values(project_object, operation['key'])
    elif operation_name == 'move':
        values = get_path_values(project_object, operation['from'])
        if not values:
            raise FormatError('path_missing', path=operation['from'])
        remove_path_values(project_object, operation['from'])
        set_path_values(
            project_object,
            operation['to'],
            apply_value_operations(
                format_definition, operation.get('value_operations', []), values[0], project_object, migration
            ),
        )
    elif operation_name == 'copy':
        set_path_values(project_object, operation['to'], get_path_values(project_object, operation['from'])[0])
    elif operation_name == 'map':
        for path in operation['keys']:
            for holder, key in find_path_targets(project_object, path):
                holder[key] = apply_value_operations(
                    format_definition, operation['value_operations'], holder[key], project_object, migration
                )
    elif operation_name == 'append':
        for holder, key in find_path_targets(project_object, operation['key']):
            holder[key].extend(copy.deepcopy(operation['items']))
    elif operation_name == 'truncate':
        for holder, key in find_path_targets(project_object, operation['key']):
            value = holder[key]
            if isinstance(value, list):
                del value[operation['length'] :]
            else:
                holder[key] = {
                    field_key: field_value
                    for field_key, field_value in value.items()
                    if int(field_key) < operation['length']
                }
    elif operation_name == 'version':
        object_version = operation['set']
        if 'effect_of' in operation:
            effect = project_object[operation['effect_of']]
            effect_versions = object_versions.setdefault('effects', {})
            if object_version == LATEST_VERSION_KEY:
                object_version = get_latest_object_version(format_definition, EFFECT_KEY_PREFIX + effect)
            if not operation.get('if_absent') or effect not in effect_versions:
                effect_versions[effect] = object_version
        else:
            if object_version == LATEST_VERSION_KEY:
                object_version = get_latest_object_version(format_definition, operation['type'])
            if not operation.get('if_absent') or operation['type'] not in object_versions:
                object_versions[operation['type']] = object_version
    elif operation_name == 'rebase':
        base = operation['base']
        defaults = format_definition['releases'][get_latest_firmware_release(format_definition)][
            base['release']
        ][project_object[base['by']]]
        rebased_items = [expand_template(operation['item'], entry) for entry in defaults]
        original_items = project_object[operation['key']]
        items_by_position = list(enumerate(original_items[:-1])) + (
            [(len(rebased_items) - 1, original_items[-1])] if original_items else []
        )
        for position, item in items_by_position:
            rebased_items[position].update(
                {
                    field_key: copy.deepcopy(field_value)
                    for field_key, field_value in item.items()
                    if field_key not in operation.get('keep', [])
                }
            )
        project_object[operation['key']] = rebased_items
    elif operation_name == 'select':
        position = find_ancestor_field(ancestors, operation['position'])
        keyed = project_object.get(operation['from'], {})
        if str(position) in keyed:
            project_object[operation['key']] = keyed[str(position)]
    elif operation_name == 'collect':
        collected_items = []
        for item in get_path_values(project_object, operation['from']):
            if not matches_condition(item, operation['where']):
                continue
            collected_item = {}
            for key, path in operation['take'].items():
                values = get_path_values(item, path)
                if values:
                    collected_item[key] = copy.deepcopy(values[0])
            if all(
                {field_key: existing_item.get(field_key) for field_key in operation['distinct']}
                != {field_key: collected_item.get(field_key) for field_key in operation['distinct']}
                for existing_item in collected_items
            ):
                collected_items.append(collected_item)
        project_object[operation['to']] = collected_items
    elif operation_name == 'flatten':
        items = []
        for element in project_object.pop(operation['from']):
            for item in element[operation['items']]:
                for new_key, element_key in operation['take'].items():
                    item[new_key] = element[element_key]
                items.append(item)
        project_object[operation['to']] = sorted(
            items, key=lambda candidate_item: candidate_item[operation['sort']]
        )
    elif operation_name == 'transpose':
        positions = project_object.pop(operation['from'])
        transposed_items = []
        for key_value in project_object.pop(operation['keys']):
            transposed_item = copy.deepcopy(operation['item'])
            transposed_item[operation['match']] = key_value
            column = [copy.deepcopy(operation['fill']) for _ in positions]
            for index, entries in enumerate(positions):
                for entry in entries:
                    if are_equal_except(entry[operation['match']], key_value, operation.get('ignore', [])):
                        column[index] = {
                            field_key: field_value
                            for field_key, field_value in entry.items()
                            if field_key != operation['match']
                        }
            transposed_item[operation['list']] = column
            transposed_items.append(transposed_item)
        project_object[operation['to']] = transposed_items
    elif operation_name == 'join':
        source = project_object.pop(operation['from'])
        for element in project_object[operation['to']]:
            for item in source:
                if are_equal_except(
                    item[operation['match']], element[operation['match']], operation.get('ignore', [])
                ):
                    for source_key, target_key in operation['take'].items():
                        element[target_key] = item[source_key]
    else:
        raise FormatError('unknown_operation', operation=operation)


def group_migrations_by_start_version(format_definition):
    migrations_by_version = {}
    for migration in format_definition['steps']:
        object_type = EFFECT_KEY_PREFIX + migration['effect_name'] if 'effect_name' in migration else migration['object_type']
        migrations_by_version[(object_type, migration['from_version'])] = dict(migration, object_type=object_type)
    return migrations_by_version


def get_upgrade_order(format_definition, name):
    order = []
    for object_type in format_definition['files']['project_files'][name]['object_migration_order']:
        if object_type == EVERY_EFFECT:
            order += [
                EFFECT_KEY_PREFIX + effect_name
                for effect_name in get_release_table(
                    format_definition,
                    'effect_slot',
                    get_latest_object_version(format_definition, 'effect_slot'),
                    'effect_names',
                )
            ]
        else:
            order.append(object_type)
    return order


def get_object_version(object_versions, object_type):
    if object_type.startswith(EFFECT_KEY_PREFIX):
        return object_versions.get('effects', {}).get(object_type[len(EFFECT_KEY_PREFIX) :])
    return object_versions.get(object_type)


def set_object_version(object_versions, object_type, object_version):
    if object_type.startswith(EFFECT_KEY_PREFIX):
        object_versions.setdefault('effects', {})[object_type[len(EFFECT_KEY_PREFIX) :]] = object_version
    else:
        object_versions[object_type] = object_version


def find_objects_of_type(format_definition, name, content, object_versions, object_type):
    matching_objects = []
    target_type = 'effect_slot' if object_type.startswith(EFFECT_KEY_PREFIX) else object_type

    def collect_matching_object(visited_type, object_version, result, ancestors):
        if visited_type == target_type:
            matching_objects.append((result, ancestors))

    ProjectCodec(format_definition, ObjectVisitor(collect_matching_object), object_versions).process_object(
        get_file_object_type(format_definition, name), content
    )
    if object_type.startswith(EFFECT_KEY_PREFIX):
        effect = object_type[len(EFFECT_KEY_PREFIX) :]
        matching_objects = [
            (matching_object, parent_objects)
            for matching_object, parent_objects in matching_objects
            if isinstance(matching_object, dict) and matching_object.get('type') == effect
        ]
    return matching_objects


def upgrade_project_file(format_definition, name, entry):
    object_versions = copy.deepcopy(entry['versions'])
    content = copy.deepcopy(entry['content'])
    migrations_by_version = group_migrations_by_start_version(format_definition)
    for object_type in get_upgrade_order(format_definition, name):
        object_version = get_object_version(object_versions, object_type)
        latest_object_version = get_latest_object_version(format_definition, object_type)
        while object_version is not None and object_version != latest_object_version:
            migration = migrations_by_version.get((object_type, object_version))
            if migration is None and latest_object_version is None:
                break
            if migration is None:
                raise FormatError(
                    'no_step',
                    file=name,
                    object=object_type,
                    version=object_version,
                    latest=latest_object_version,
                )
            for project_object, ancestors in find_objects_of_type(
                format_definition, name, content, object_versions, object_type
            ):
                for operation in migration['operations']:
                    apply_migration_operation(
                        format_definition, operation, project_object, object_versions, migration, ancestors
                    )
            object_version = migration['to_version']
            set_object_version(object_versions, object_type, object_version)
    return decode_project_file(
        format_definition,
        name,
        encode_project_file(
            format_definition,
            name,
            {'versions': get_latest_object_versions(format_definition), 'content': content},
        ),
    )


def has_pattern_events(files, condition, track_index, pattern_index):
    content = files.get(condition['file'])
    if content is None:
        return False
    for track_entry in content['tracks']:
        if track_entry['track'] == track_index:
            for pattern_entry in track_entry['patterns']:
                if pattern_entry['pattern'] == pattern_index and pattern_entry[condition['events_field']]:
                    return True
    return False


def has_automation_points(files, condition, track_index, pattern_index):
    content = files.get(condition['file'])
    if content is None:
        return False
    for track_entry in content['tracks']:
        if track_entry['track'] == track_index:
            for lane in track_entry['lanes']:
                if lane['patterns'][pattern_index]['points']:
                    return True
    return False


def is_effect_playing(track, condition, pattern_index):
    for effect in get_path_values(track, condition['effect_path']):
        if effect['type'] != condition['effect_type']:
            continue
        parameters = effect['parameters']
        if all(
            parameters[parameter_offset]['pattern_locks'].get(
                str(pattern_index), parameters[parameter_offset]['value']
            )
            for parameter_offset in condition['nonzero_parameter_indices']
        ):
            return True
    return False


def should_keep_value(files, rule, track_index, track, pattern_index, pattern):
    for condition in rule['skip_if_any']:
        if 'pattern_differs_from' in condition:
            if any(
                pattern[field_key] != field_value for field_key, field_value in condition['pattern_differs_from'].items()
            ):
                return True
        elif 'has_events' in condition:
            if has_pattern_events(files, condition['has_events'], track_index, pattern_index):
                return True
        elif 'has_automation_points' in condition:
            if has_automation_points(files, condition['has_automation_points'], track_index, pattern_index):
                return True
        elif 'has_active_effect' in condition:
            if is_effect_playing(track, condition['has_active_effect'], pattern_index):
                return True
        else:
            raise FormatError('unknown_condition', condition=condition)
    return False


def apply_project_load_rules(format_definition, files, settings=None):
    settings = settings or {}
    for rule in format_definition['load']:
        if rule['target_file'] not in files:
            continue
        value = settings.get(rule['device_setting'], rule['default_value'])
        if value not in list_names(get_table(format_definition, rule['name_table'])):
            raise FormatError(
                'not_a_name',
                field=rule['device_setting'],
                value=value,
                names=list_names(get_table(format_definition, rule['name_table'])),
            )
        content = files[rule['target_file']]
        for track_index, track in enumerate(content[rule['tracks_field']]):
            for pattern_index, pattern in enumerate(track[rule['patterns_field']]):
                if not should_keep_value(files, rule, track_index, track, pattern_index, pattern):
                    pattern[rule['pattern_field']] = value
    return files
