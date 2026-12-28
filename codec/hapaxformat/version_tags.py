from ...definitions.catalog import (
    EFFECT_KEY_PREFIX,
    get_latest_firmware_release,
    get_latest_object_version,
    list_known_object_versions,
)
from ..errors import FormatError
from .streams import ObjectVisitor


def record_object_version(table_of_versions, name, object_version, object_label, offset):
    recorded = table_of_versions.setdefault(name, object_version)
    if recorded != object_version:
        raise FormatError(
            'two_versions', object=object_label, offset=offset, version=object_version, other_version=recorded
        )


def process_object_tag(codec, object_type):
    object_definition = codec.format_definition['objects']['objects'][object_type]
    tag = int(object_definition['tag'], 16)
    object_versions = list_known_object_versions(codec.format_definition, object_type)
    if codec.io.reading:
        offset = codec.io.get_offset()
        object_version = codec.io.read_object_version(object_type, tag)
        if object_version not in object_versions:
            raise FormatError(
                'unknown_version',
                object=object_type,
                tag=tag,
                offset=offset,
                version=object_version,
                known=object_versions,
            )
        record_object_version(codec.object_versions, object_type, object_version, object_type, offset)
        return object_version
    object_version = codec.object_versions.get(object_type)
    if object_version is None and isinstance(codec.io, ObjectVisitor):
        object_version = get_latest_object_version(codec.format_definition, object_type)
    if object_version is None:
        raise FormatError(
            'no_version',
            object=object_type,
            release=get_latest_firmware_release(codec.format_definition),
            latest=get_latest_object_version(codec.format_definition, object_type),
        )
    if object_version not in object_versions:
        raise FormatError(
            'version_not_read', object=object_type, version=object_version, known=object_versions
        )
    codec.io.write_object_version(object_type, tag, object_version)
    return object_version


def process_effect_version(codec, effect):
    object_versions = list_known_object_versions(codec.format_definition, EFFECT_KEY_PREFIX + effect)
    if codec.io.reading:
        offset = codec.io.get_offset()
        object_version = codec.io.read_effect_version(effect)
        if object_version not in object_versions:
            raise FormatError(
                'unknown_effect_version',
                effect=effect,
                offset=offset,
                version=object_version,
                known=object_versions,
            )
        record_object_version(
            codec.object_versions.setdefault('effects', {}),
            effect,
            object_version,
            EFFECT_KEY_PREFIX + effect,
            offset,
        )
        return object_version
    object_version = codec.object_versions.get('effects', {}).get(effect)
    if object_version is None and isinstance(codec.io, ObjectVisitor):
        object_version = get_latest_object_version(codec.format_definition, EFFECT_KEY_PREFIX + effect)
    if object_version is None:
        raise FormatError(
            'no_effect_version',
            effect=effect,
            release=get_latest_firmware_release(codec.format_definition),
            latest=get_latest_object_version(codec.format_definition, EFFECT_KEY_PREFIX + effect),
        )
    if object_version not in object_versions:
        raise FormatError(
            'effect_version_not_read', effect=effect, version=object_version, known=object_versions
        )
    codec.io.write_effect_version(effect, object_version)
    return object_version


def reject_unknown_versions(format_definition, name, object_versions):
    known_types = list(format_definition['objects']['objects']) + ['effects']
    known_effects = sorted(
        {
            effect
            for firmware_release in format_definition['releases'].values()
            for effect in firmware_release['written_object_versions'].get('effects', {})
        }
    )
    for path, given, known_keys in (
        (['versions'], object_versions, known_types),
        (['versions', 'effects'], object_versions.get('effects', {}), known_effects),
    ):
        for key in given:
            if key not in known_keys:
                raise FormatError('unknown_field', field=key, known=known_keys).with_location(name, path)
