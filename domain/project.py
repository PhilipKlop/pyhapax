from .arrangement import Section, Song
from .errors import (
    DomainError,
    InvalidValueError,
    NameLookupError,
)
from .event_collections import remove_event, resolve_index
from .memory import check_capacity, count_project_events
from .modulation import ProjectLfo
from .names import find_by_name
from .numbers import require_iterable, validate_integer
from .project_settings import MEMORY_POOLS, ProjectSettings
from .references import PATTERNS_PER_TRACK, TRACK_COUNT
from .timing import TICKS_PER_WHOLE_NOTE, calculate_sixteenth_notes_per_bar
from .track import Track


class ProjectEditor(ProjectSettings):
    __slots__ = ('_data', '_panel', '_tracks', '_revision')

    @property
    def tracks(self):
        return self._tracks

    @property
    def quantize(self):
        return self._stored_quantize

    @quantize.setter
    def quantize(self, value):
        self._stored_quantize = value
        for track in self.tracks:
            track.quantize = value

    @property
    def lfo_a(self) -> ProjectLfo:
        return ProjectLfo(self.raw['lfo_a'])

    @property
    def lfo_b(self) -> ProjectLfo:
        return ProjectLfo(self.raw['lfo_b'])

    @property
    def track_order(self) -> tuple[int, ...]:
        return tuple(self.raw['track_order'])

    @track_order.setter
    def track_order(self, order):
        indices = [resolve_index(self.tracks, track, 'track') for track in require_iterable('track indices', order)]
        if len(indices) != TRACK_COUNT:
            raise InvalidValueError(f'Expected {TRACK_COUNT} track indices, got {len(indices)}')
        self.raw['track_order'] = indices

    def _check_capacity(self, **additions):
        check_capacity(self._data, MEMORY_POOLS, **additions)

    def copy_pattern_row(self, source_index: int, target_index: int) -> None:
        validate_integer('Source pattern', source_index, 0, PATTERNS_PER_TRACK - 1)
        validate_integer('Target pattern', target_index, 0, PATTERNS_PER_TRACK - 1)
        if source_index == target_index:
            return
        incoming = count_project_events(self._data, pattern_index=source_index)
        outgoing = count_project_events(self._data, pattern_index=target_index)
        self._check_capacity(**(incoming - outgoing))
        for track in self.tracks:
            track.patterns[target_index]._replace_from(track.patterns[source_index])

    def __init__(self, data, panel):
        self._revision = 0
        self._data = data
        self._panel = panel
        self._tracks = tuple(Track(self, track_index) for track_index in range(TRACK_COUNT))

    @property
    def raw(self):
        return self._data.settings

    @property
    def time_signature(self):
        numerator, denominator = self._stored_time_signature.split('/')
        return int(numerator), int(denominator)

    @time_signature.setter
    def time_signature(self, signature):
        previous = self._stored_time_signature
        self._stored_time_signature = signature
        if self._stored_time_signature == previous:
            return
        for track in self.tracks:
            for pattern in track.patterns:
                if not pattern.raw['length_set_by_hand']:
                    if pattern._has_content():
                        pattern.raw['length_set_by_hand'] = True
                    else:
                        pattern._resize(self.sixteenth_notes_per_bar)

    @property
    def sixteenth_notes_per_bar(self):
        return calculate_sixteenth_notes_per_bar(*self.time_signature)

    @property
    def ticks_per_beat(self):
        return TICKS_PER_WHOLE_NOTE // self.time_signature[1]

    @property
    def sections(self):
        return tuple(Section(self, raw) for raw in self.raw['sections'])

    def get_section_by_number(self, section_number):
        for section in self.sections:
            if section.number == section_number:
                return section
        raise NameLookupError('The project has no section numbered %r' % (section_number,))

    @property
    def song(self):
        return Song(self)

    def get_track_by_name(self, name):
        return find_by_name(self.tracks, name, 'track')

    def get_section_by_name(self, name):
        return find_by_name(self.sections, name, 'section')

    def remove_section(self, section):
        if not isinstance(section, Section) or section.project is not self:
            raise InvalidValueError('Expected a section from this project')
        entry_count = sum(entry['section'] == section.number for entry in self.raw['song'])
        if entry_count:
            raise DomainError(f'Section {section.number} is used by {entry_count} song entries')
        remove_event(self.raw['sections'], section.raw, 'section')

    def add_section(self, name):
        sections = self.raw['sections']
        self._section_count.check_count(len(sections) + 1)
        section_numbers = {section['number'] for section in sections}
        number = (max(section_numbers, default=-1) + 1) % 256
        while number in section_numbers:
            number = (number + 1) % 256
        raw = dict(
            number=number,
            name=Section.name.accept(name),
            patterns=[track.current_pattern.index for track in self.tracks],
            muted=[bool(track.pattern_muted) for track in self.tracks],
        )
        sections.append(raw)
        return Section(self, raw)
