from importlib import import_module

_EXPORTS = {
    'HapaxError': '.errors',
    'CodecError': '.codec.errors',
    'DomainError': '.domain.errors',
    'ValidationIssue': '.compatibility.issues',
    'CopyError': '.domain.errors',
    'CapacityError': '.domain.errors',
    'NameLookupError': '.domain.errors',
    'InvalidValueError': '.domain.errors',
    'DetachedObjectError': '.domain.errors',
    'AFTR': '.domain.choices',
    'AutomationLane': '.domain.automation',
    'AutomationPoint': '.domain.automation',
    'DESTINATION_LABELS': '.domain.automation',
    'DRUM': '.domain.choices',
    'DRUM_LANE_COUNT': '.domain.references',
    'DrumLane': '.domain.drums',
    'EXPRESSION_CURVE_NAMES': '.domain.events',
    'EventSelection': '.domain.selection',
    'Effect': '.domain.effects',
    'EFFECT_TYPES': '.domain.choices',
    'SETTING_VALUES': '.domain.choices',
    'get_setting_values': '.domain.choices',
    'LIVE_SCALES': '.domain.choices',
    'PROJECT_SCALES': '.domain.choices',
    'ProjectLfo': '.domain.modulation',
    'MatrixRow': '.domain.modulation',
    'Hit': '.domain.drums',
    'MPE': '.domain.choices',
    'MpeNote': '.domain.events',
    'Note': '.domain.events',
    'PATTERNS_PER_TRACK': '.domain.references',
    'PATTERN_COLOR_NAMES': '.domain.colors',
    'POLY': '.domain.choices',
    'Pattern': '.domain.pattern',
    'Project': '.project',
    'Section': '.domain.arrangement',
    'Song': '.domain.arrangement',
    'SongEntry': '.domain.arrangement',
    'TICKS_PER_QUARTER_NOTE': '.domain.timing',
    'TICKS_PER_SIXTEENTH_NOTE': '.domain.timing',
    'TICKS_PER_WHOLE_NOTE': '.domain.timing',
    'TRACK_COUNT': '.domain.references',
    'TRACK_TYPES': '.domain.choices',
    'TimedEvent': '.domain.events',
    'Track': '.domain.track',
    'format_note_name': '.domain.pitch',
    'parse_note_number': '.domain.pitch',
}

__all__ = ('codec', *_EXPORTS)


def __getattr__(name):
    if name == 'codec':
        return import_module('.codec', __name__)
    if name not in _EXPORTS:
        raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
    value = getattr(import_module(_EXPORTS[name], __name__), name)
    globals()[name] = value
    return value


def __dir__():
    return sorted(set(globals()) | set(__all__))
