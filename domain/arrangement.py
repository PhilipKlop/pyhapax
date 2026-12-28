from collections.abc import Sequence

from .errors import InvalidValueError
from .event_collections import require_attached, resolve_index
from .numbers import validate_integer
from .references import PATTERNS_PER_TRACK
from .settings import (
    ListElements,
    Reference,
    RepeatWarning,
    Setting,
    StoredValue,
    WritePolicy,
)
from .timing import convert_units
from .values import Index, IntegerRange, Latin1Text, validate_boolean


class Section:
    __slots__ = ('_project', '_raw')

    _location = 'project.dat sections[]'

    number = StoredValue[int]()
    name = Setting(must_be=Latin1Text(), write_policy=WritePolicy.CHECK_ENCODING)
    _repeated_number = RepeatWarning(
        key='number', consequence='The song plays the first section with this number.'
    )
    _pattern_indices = ListElements(key='patterns', each_must_be=Index(PATTERNS_PER_TRACK))

    @property
    def project(self):
        return self._project

    def __init__(self, project, raw):
        self._project = project
        self._raw = raw

    @property
    def raw(self):
        return require_attached(self._raw, self.project.raw['sections'])

    def __repr__(self):
        return '<Section %d %s>' % (self.number, self.name)

    def duplicate(self, name):
        source = self.raw
        section = self.project.add_section(name)
        section.raw.update(patterns=source['patterns'].copy(), muted=source['muted'].copy())
        return section

    @property
    def patterns(self):
        selected = []
        for track_index, index in enumerate(self.raw['patterns']):
            patterns = self.project.tracks[track_index].patterns
            selected.append(patterns[resolve_index(patterns, index, 'pattern')])
        return tuple(selected)

    @property
    def muted(self):
        return tuple(bool(muted) for muted in self.raw['muted'])

    def select_pattern(self, track, pattern):
        index = resolve_index(self.project.tracks, track, 'track')
        self.raw['patterns'][index] = resolve_index(self.project.tracks[index].patterns, pattern, 'pattern')

    def mute_track(self, track, muted=True):
        index = resolve_index(self.project.tracks, track, 'track')
        self.raw['muted'][index] = validate_boolean(muted, 'muted')

    def unmute_track(self, track):
        self.mute_track(track, False)

    @staticmethod
    def _follow_reference(entry, number):
        return entry.project.get_section_by_number(number)

    @staticmethod
    def _resolve_reference(entry, value):
        raise AttributeError('section is read-only')


class SongEntry:
    __slots__ = ('_project', '_raw')

    _location = 'project.dat song[]'

    section = Reference(Section, lookup=Section.number)
    duration_in_sixteenth_notes = Setting(
        must_be=IntegerRange(0, 65535), label='Song entry duration in sixteenth notes', write_policy=WritePolicy.CHECK_ENCODING
    )

    @property
    def project(self):
        return self._project

    def __init__(self, project, raw):
        self._project = project
        self._raw = raw

    @property
    def raw(self):
        return require_attached(self._raw, self.project.raw['song'])

    def __repr__(self):
        return '<SongEntry %s %d sixteenth notes>' % (self.section.name, self.duration_in_sixteenth_notes)

    @property
    def duration_in_bars(self):
        return self.duration_in_sixteenth_notes / self.project.sixteenth_notes_per_bar

    @duration_in_bars.setter
    def duration_in_bars(self, value):
        self.duration_in_sixteenth_notes = convert_units(
            value, self.project.sixteenth_notes_per_bar, 'sixteenth notes'
        )


class Song(Sequence):
    __slots__ = ('_project',)

    @property
    def project(self):
        return self._project

    def __init__(self, project):
        self._project = project

    def __len__(self):
        return len(self.project.raw['song'])

    def __getitem__(self, index):
        entry = self.project.raw['song'][index]
        if isinstance(index, slice):
            return tuple(SongEntry(self.project, item) for item in entry)
        return SongEntry(self.project, entry)

    def append_section(self, section, *, duration_in_bars=None, duration_in_sixteenth_notes=None):
        return self.insert_section(
            len(self),
            section,
            duration_in_bars=duration_in_bars,
            duration_in_sixteenth_notes=duration_in_sixteenth_notes,
        )

    def insert_section(self, index, section, *, duration_in_bars=None, duration_in_sixteenth_notes=None):
        validate_integer('Song index', index, 0, len(self))
        if (
            not isinstance(section, Section)
            or section.project is not self.project
            or self.project.get_section_by_number(section.number).raw is not section.raw
        ):
            raise InvalidValueError('Expected a section from this project')
        if (duration_in_bars is None) == (duration_in_sixteenth_notes is None):
            raise InvalidValueError('Specify exactly one of duration_in_bars and duration_in_sixteenth_notes')
        if duration_in_bars is not None:
            duration_in_sixteenth_notes = convert_units(
                duration_in_bars, self.project.sixteenth_notes_per_bar, 'sixteenth notes'
            )
        duration = SongEntry.duration_in_sixteenth_notes.accept(duration_in_sixteenth_notes)
        raw = dict(section=section.number, duration_in_sixteenth_notes=duration)
        self.project.raw['song'].insert(index, raw)
        return SongEntry(self.project, raw)

    def duplicate_entry(self, index):
        entry = self[validate_integer('Song index', index, 0, len(self) - 1)]
        return self.insert_section(
            index + 1, entry.section, duration_in_sixteenth_notes=entry.duration_in_sixteenth_notes
        )

    def move_entry(self, index, target_index):
        validate_integer('Song index', index, 0, len(self) - 1)
        validate_integer('Destination index', target_index, 0, len(self) - 1)
        entries = self.project.raw['song']
        entries.insert(target_index, entries.pop(index))

    def remove_entry(self, index):
        index = validate_integer('Song index', index, 0, len(self) - 1)
        del self.project.raw['song'][index]

    def clear(self):
        self.project.raw['song'].clear()
