from copy import deepcopy

from ..storage import EventCollection
from .automation import (
    copy_automation,
)
from .colors import PATTERN_COLOR_NAMES, PATTERN_COLORS, convert_led_level_to_srgb
from .drums import DrumLane, Hit, resolve_drum_lane
from .errors import (
    CopyError,
    InvalidValueError,
)
from .event_collections import (
    find_events_at_tick,
    find_replaced_events,
    insert_event,
    remove_event,
    remove_events,
    resolve_index,
)
from .events import INITIAL_EXPRESSION_CURVES, MpeNote, Note
from .memory import count_events, count_project_events
from .numbers import MIDI_DATA_LIMITS, validate_integer
from .pattern_settings import PatternSettings
from .pitch import parse_note_number
from .selection import EventSelection, EventTransforms
from .timing import (
    TICKS_PER_SIXTEENTH_NOTE,
    convert_units,
    resolve_ticks,
    resolve_window,
)
from .track_types import AFTR, DRUM, MPE, POLY
from .values import validate_choice


def describe_track_type(track):
    article = 'an' if track.type in (MPE, AFTR) else 'a'
    return f'Track {track.number} is {article} {track.type} track'


class Pattern(PatternSettings, EventTransforms):
    __slots__ = ('_track', '_index')

    @property
    def track(self):
        return self._track

    @property
    def index(self):
        return self._index

    def __init__(self, track, index):
        self._track = track
        self._index = index

    def __repr__(self):
        return '<Pattern %d of track %d, %d sixteenth notes>' % (
            self.number,
            self.track.number,
            self.length_in_sixteenth_notes,
        )

    @property
    def raw(self):
        return self.track.raw['patterns'][self.index]

    @property
    def number(self):
        return self.index + 1

    @property
    def project(self):
        return self.track.project

    @property
    def length_in_sixteenth_notes(self):
        return self._stored_length

    @length_in_sixteenth_notes.setter
    def length_in_sixteenth_notes(self, sixteenth_notes):
        self._resize(Pattern._stored_length.accept(sixteenth_notes))
        self.raw['length_set_by_hand'] = True

    def reset_length(self) -> None:
        self._resize(self.project.sixteenth_notes_per_bar)
        self.raw['length_set_by_hand'] = False

    def _resize(self, length):
        self.raw['length_in_sixteenth_notes'] = length
        if self.raw['loop_start_in_ticks'] >= self.length_in_ticks:
            self.raw.update(loop_start_in_ticks=0, loop_end_in_ticks=None)
        if self.track.raw['current_pattern'] == self.index:
            self.track._reset_step_page()

    def _has_content(self):
        if any(self.raw[key] is not None for key in ('program_change', 'bank_lsb', 'bank_msb')):
            return True
        if any(self.raw[key] != '--' for key in ('follow_action_1', 'follow_action_2')):
            return True
        if any(self._get_pattern_events(collection) for collection in EventCollection):
            return True
        if any(lane.raw['patterns'][self.index]['points'] for lane in self.track.automation_lanes):
            return True
        return any(
            str(self.index) in parameter['pattern_locks']
            for effect in self.track.effects
            for parameter in effect.raw['parameters']
        )

    @property
    def color_rgb(self):
        return PATTERN_COLORS[(self.raw['color'] - 1) & 0x0F]

    @property
    def color_srgb(self):
        return tuple(convert_led_level_to_srgb(level) for level in self.color_rgb)

    @property
    def color_name(self):
        return PATTERN_COLOR_NAMES[(self.raw['color'] - 1) & 0x0F]

    @property
    def length_in_ticks(self):
        return self.length_in_sixteenth_notes * TICKS_PER_SIXTEENTH_NOTE

    @property
    def length_in_bars(self):
        return self.length_in_sixteenth_notes / self.project.sixteenth_notes_per_bar

    def _get_pattern_events(self, collection):
        return self.project._data.get_events(collection, self.track.index, self.index)

    def _create_event(
        self,
        position_in_ticks,
        position_in_sixteenth_notes,
        position_in_beats,
        length_in_ticks,
        length_in_sixteenth_notes,
        length_in_beats,
        velocity,
        chance,
    ):
        defaults = self.track.raw
        position = resolve_ticks(
            self.project, 'position', position_in_ticks, position_in_sixteenth_notes, position_in_beats
        )
        length = resolve_ticks(
            self.project,
            'length',
            length_in_ticks,
            length_in_sixteenth_notes,
            length_in_beats,
            defaults['new_note_length_in_ticks'],
        )
        inherited = length_in_ticks is None and length_in_sixteenth_notes is None and length_in_beats is None
        event_type = MpeNote if inherited or self.track.type in (MPE, AFTR) else Note
        return dict(
            position_in_ticks=Note._stored_position.accept(position),
            length_in_ticks=event_type.length_in_ticks.accept(length),
            muted=False,
            velocity=Note.velocity.accept(defaults['new_note_velocity'] if velocity is None else velocity),
            chance=Note.chance.accept(defaults['new_note_chance'] if chance is None else chance),
            math=defaults['new_note_math'],
            roll=defaults['new_note_roll'],
        )

    def _get_or_create_events(self, collection):
        return self.project._data.get_or_create_events(collection, self.track.index, self.index)

    def add_note(
        self,
        pitch,
        *,
        position_in_ticks=None,
        position_in_sixteenth_notes=None,
        position_in_beats=None,
        length_in_ticks=None,
        length_in_sixteenth_notes=None,
        length_in_beats=None,
        velocity=None,
        chance=None,
        math=None,
        roll=None,
        infinite=False,
        note_off_velocity=0,
    ):
        if self.track.type not in (POLY, MPE, AFTR):
            raise InvalidValueError(
                f'Track {self.track.number} is a {self.track.type} track. add_note requires a POLY, MPE or AFTR track'
            )
        note = self._create_event(
            position_in_ticks,
            position_in_sixteenth_notes,
            position_in_beats,
            length_in_ticks,
            length_in_sixteenth_notes,
            length_in_beats,
            velocity,
            chance,
        )
        note.update(infinite=False, pitch=Note.pitch.accept(pitch), note_off_velocity=0)
        event_type = Note
        if self.track.type in (MPE, AFTR):
            event_type = MpeNote
            note['curves'] = deepcopy(INITIAL_EXPRESSION_CURVES)
        event = event_type(self, note)
        event.math = note['math'] if math is None else math
        event.roll = note['roll'] if roll is None else roll
        event.infinite = infinite
        event.note_off_velocity = note_off_velocity
        self._insert_event(event)
        return event

    def _insert_event(self, event):
        events = self._get_pattern_events(event._collection)
        same_tick = find_events_at_tick(events, event.position_in_ticks)
        replaced = find_replaced_events(same_tick, [event.raw])
        growth = count_events(event._collection, [event.raw])
        growth.subtract(count_events(event._collection, replaced))
        self.project._check_capacity(**growth)
        if replaced:
            remove_events(events, replaced)
            self.project._revision += 1
        insert_event(self._get_or_create_events(event._collection), event._raw)

    def add_hit(
        self,
        lane,
        *,
        position_in_ticks=None,
        position_in_sixteenth_notes=None,
        position_in_beats=None,
        length_in_ticks=None,
        length_in_sixteenth_notes=None,
        length_in_beats=None,
        velocity=None,
        chance=None,
        transpose=0,
        math=None,
        roll=None,
    ):
        if self.track.type != DRUM:
            raise InvalidValueError(f'{describe_track_type(self.track)}. add_hit requires a DRUM track')
        lane = resolve_drum_lane(self.track, lane)
        raw = self._create_event(
            position_in_ticks,
            position_in_sixteenth_notes,
            position_in_beats,
            length_in_ticks,
            length_in_sixteenth_notes,
            length_in_beats,
            velocity,
            chance,
        )
        raw.update(lane=lane, original_velocity=raw['velocity'], transpose=0)
        hit = Hit(self, raw)
        hit.transpose = transpose
        hit.math = raw['math'] if math is None else math
        hit.roll = raw['roll'] if roll is None else roll
        self._insert_event(hit)
        return hit

    def _discard_events(self, collection):
        self.project._data.discard_events(collection, self.track.index, self.index)

    def _remove_event(self, event, event_type):
        if type(event) is not event_type or event.pattern is not self:
            raise InvalidValueError(f'Expected a {event_type.__name__} from this pattern')
        events = self._get_pattern_events(event_type._collection)
        remove_event(events, event.raw, event._type_name)
        self.project._revision += 1
        if not events:
            self._discard_events(event_type._collection)

    def remove_note(self, note):
        event_type = MpeNote if isinstance(note, MpeNote) else Note
        self._remove_event(note, event_type)

    def remove_hit(self, hit):
        self._remove_event(hit, Hit)

    def _replace_locks(self, source=None):
        for effect in self.track.effects:
            for parameter in effect.raw['parameters']:
                locks = parameter['pattern_locks']
                if source is not None and str(source.index) in locks:
                    locks[str(self.index)] = locks[str(source.index)]
                else:
                    locks.pop(str(self.index), None)
            effect._refresh_parameters()

    def clear(self, *parts):
        available = (*(collection.value for collection in EventCollection), 'automation', 'locks')
        for part in parts:
            validate_choice('pattern content', part, available)
        self.project._revision += 1
        for part in parts or available:
            if part == 'automation':
                for lane in self.track.automation_lanes:
                    lane.raw['patterns'][self.index]['points'].clear()
            elif part == 'locks':
                self._replace_locks()
            else:
                self._discard_events(EventCollection(part))

    def duplicate_to(self, pattern):
        target = self.track.patterns[resolve_index(self.track.patterns, pattern, 'pattern')]
        target.copy_from(self)
        return target

    def resize(self, *, length_in_sixteenth_notes=None, length_in_beats=None, length_in_bars=None):
        if sum(value is not None for value in (length_in_sixteenth_notes, length_in_beats, length_in_bars)) != 1:
            raise InvalidValueError('Specify pattern length in exactly one unit (bars, beats or sixteenth notes)')
        if length_in_bars is not None:
            self.length_in_sixteenth_notes = convert_units(
                length_in_bars, self.project.sixteenth_notes_per_bar, 'sixteenth notes'
            )
            return
        ticks = resolve_ticks(self.project, 'length', None, length_in_sixteenth_notes, length_in_beats)
        if ticks % TICKS_PER_SIXTEENTH_NOTE:
            raise InvalidValueError(
                f'Pattern length {ticks} ticks is not a multiple of {TICKS_PER_SIXTEENTH_NOTE} ticks (a sixteenth note)'
            )
        self.length_in_sixteenth_notes = ticks // TICKS_PER_SIXTEENTH_NOTE

    def copy_from(self, source):
        if not isinstance(source, Pattern):
            raise CopyError('Expected a source pattern')
        if source is self:
            return
        if source.track is not self.track:
            for hit in source.hits:
                Hit.pitch.check(DrumLane(self.track, hit.lane.index).note, hit.transpose)
        incoming = count_project_events(source.project._data, source.track.index, source.index)
        outgoing = count_project_events(self.project._data, self.track.index, self.index)
        self.project._check_capacity(**(incoming - outgoing))
        self._replace_from(source)

    def _replace_from(self, source):
        copy_automation(source, self)
        self.project._revision += 1
        self.track.raw['patterns'][self.index] = dict(deepcopy(source.raw), number=self.index)
        for collection in EventCollection:
            events = deepcopy(source._get_pattern_events(collection))
            self._discard_events(collection)
            if events:
                self._get_or_create_events(collection).extend(events)
        if self.track is source.track:
            self._replace_locks(source)
        if self.track.raw['current_pattern'] == self.index:
            self.track._reset_step_page()

    def _get_active_events(self):
        if self.track.type == DRUM:
            return self.hits
        return self.notes if self.track.type == POLY else self.mpe_notes

    def select_events(
        self,
        *,
        pitch=None,
        lane=None,
        min_velocity=0,
        max_velocity=127,
        start_in_ticks=None,
        start_in_sixteenth_notes=None,
        start_in_beats=None,
        end_in_ticks=None,
        end_in_sixteenth_notes=None,
        end_in_beats=None,
    ) -> EventSelection:
        start, end = resolve_window(
            self,
            start_in_ticks,
            start_in_sixteenth_notes,
            start_in_beats,
            end_in_ticks,
            end_in_sixteenth_notes,
            end_in_beats,
        )
        validate_integer('Selection start in ticks', start, 0, self.length_in_ticks - 1)
        validate_integer('Selection end in ticks', end, start + 1, self.length_in_ticks)
        validate_integer('Minimum velocity', min_velocity, *MIDI_DATA_LIMITS)
        validate_integer('Maximum velocity', max_velocity, min_velocity, MIDI_DATA_LIMITS[1])
        if lane is not None:
            if self.track.type != DRUM:
                raise InvalidValueError(f'{describe_track_type(self.track)}. Lane selection requires a DRUM track')
            lane = resolve_drum_lane(self.track, lane)
        if pitch is not None:
            pitch = parse_note_number(pitch)
        matches = []
        for event in self._get_active_events():
            if (
                not start <= event.position_in_ticks < end
                or not min_velocity <= event.velocity <= max_velocity
            ):
                continue
            if lane is not None and event.lane.index != lane:
                continue
            if pitch is not None and pitch != event.pitch:
                continue
            matches.append(event)
        return EventSelection(self, matches, origin_in_ticks=start)

    @property
    def notes(self):
        return tuple(Note(self, note_data) for note_data in self._get_pattern_events(EventCollection.NOTES))

    @property
    def mpe_notes(self):
        return tuple(
            sorted(
                (
                    MpeNote(self, note_data)
                    for note_data in self._get_pattern_events(EventCollection.MPE_NOTES)
                ),
                key=lambda note_data: note_data.position_in_ticks,
            )
        )

    @property
    def hits(self):
        return tuple(Hit(self, hit_data) for hit_data in self._get_pattern_events(EventCollection.HITS))
