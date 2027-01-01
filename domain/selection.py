from collections.abc import Sequence
from copy import deepcopy

from .drums import Hit, resolve_drum_lane
from .errors import CopyError, DetachedObjectError, InvalidValueError
from .event_collections import (
    find_replaced_events,
    get_event_key,
    get_position_in_ticks,
    remove_events,
    replace_conflicting_events,
)
from .events import MpeNote, Note
from .memory import count_events
from .numbers import is_integer, is_number, validate_integer
from .pitch import MidiPitch, format_note_name, parse_note_number
from .timing import resolve_ticks
from .values import validate_boolean


class EventTransforms:
    __slots__ = ()

    def scale_velocities(self, factor):
        if not is_number(factor) or not 0 <= factor < float('inf'):
            raise InvalidValueError(f'Velocity multiplier must be a finite number greater than or equal to zero. Got {factor!r}')
        for event in self._get_active_events():
            event.velocity = round(min(127, event.velocity * factor))

    def reverse(self):
        self._move_events(lambda event: -event.position_in_ticks - event.length_in_ticks)

    def transpose(self, semitones):
        validate_integer('Transposition', semitones, -127, 127, unit='semitones')
        events = self._get_active_events()
        if not semitones or not events:
            return
        pitches = [MidiPitch(event.pitch).transpose(semitones).number for event in events]
        if isinstance(events[0], Hit):
            for hit in events:
                hit.transpose += semitones
            return
        for note, pitch in zip(events, pitches):
            note.raw['pitch'] = format_note_name(pitch)
        self._replace_conflicting_events(events)

    def _replace_conflicting_events(self, events):
        stored = events[0]._get_events()
        return replace_conflicting_events(self.project, stored, [event.raw for event in events])

    def _move_events(self, convert_position):
        events = sorted(self._get_active_events(), key=lambda event: event.position_in_ticks)
        changed_keys = set()
        for event in events:
            if event.position_in_ticks >= self.length_in_ticks:
                continue
            position = convert_position(event) % self.length_in_ticks
            if position != event.position_in_ticks:
                event.raw['position_in_ticks'] = position
                changed_keys.add(get_event_key(event.raw))
        if changed_keys:
            events[0]._get_events().sort(key=get_position_in_ticks)
            self._replace_conflicting_events([event for event in events if get_event_key(event.raw) in changed_keys])

    def shift(self, position_in_ticks=None, *, position_in_sixteenth_notes=None, position_in_beats=None):
        position_in_ticks = resolve_ticks(
            self.project, 'shift', position_in_ticks, position_in_sixteenth_notes, position_in_beats
        )
        if not is_integer(position_in_ticks):
            raise InvalidValueError(f'Time shift must be a whole number of ticks. Got {position_in_ticks!r}')
        self._move_events(lambda event: event.position_in_ticks + position_in_ticks)

    def quantize(
        self, resolution_in_ticks=None, *, resolution_in_sixteenth_notes=None, resolution_in_beats=None
    ):
        resolution_in_ticks = resolve_ticks(
            self.project,
            'resolution',
            resolution_in_ticks,
            resolution_in_sixteenth_notes,
            resolution_in_beats,
        )
        resolution = validate_integer('Quantization interval', resolution_in_ticks, 1, self.length_in_ticks, unit='ticks')

        def find_nearest_grid_position(event):
            position = event.position_in_ticks
            previous_tick = position // resolution * resolution
            next_tick = min(previous_tick + resolution, self.length_in_ticks)
            return previous_tick if position - previous_tick < next_tick - position else next_tick

        self._move_events(find_nearest_grid_position)


class EventSelection(EventTransforms, Sequence):
    __slots__ = ('_pattern', '_events', '_track_type', '_origin_in_ticks')

    @property
    def pattern(self):
        return self._pattern

    def __init__(self, pattern, events, *, origin_in_ticks=0):
        self._origin_in_ticks = validate_integer('Selection start in ticks', origin_in_ticks, 0, 65535)
        self._pattern = pattern
        self._events = tuple(events)
        self._track_type = pattern.track.type
        expected = {'POLY': Note, 'DRUM': Hit, 'MPE': MpeNote, 'AFTR': MpeNote}[self._track_type]
        if any(type(event) is not expected or event.pattern is not pattern for event in self._events):
            raise InvalidValueError(
                f'Expected {expected.__name__} events from pattern {pattern.number} of track {pattern.track.number}'
            )

    def __len__(self):
        return len(self._events)

    def __getitem__(self, index):
        return self._events[index]

    @property
    def project(self):
        return self.pattern.project

    @property
    def length_in_ticks(self):
        return self.pattern.length_in_ticks

    def _get_active_events(self):
        if self.pattern.track.type != self._track_type:
            track = self.pattern.track
            article = 'an' if self._track_type in ('MPE', 'AFTR') else 'a'
            raise DetachedObjectError(
                f'Track {track.number} is {track.type}. The events were selected on {article} {self._track_type} track'
            )
        for event in self._events:
            event._check_attached()
        return self._events

    def _replace_conflicting_events(self, events):
        replaced = super()._replace_conflicting_events(events)
        identities = {id(event) for event in replaced}
        self._events = tuple(event for event in self._events if id(event._raw) not in identities)
        return replaced

    def set_muted(self, muted: bool) -> None:
        validate_boolean(muted, 'muted')
        for event in self._get_active_events():
            event.muted = muted

    def copy_to(
        self,
        pattern,
        *,
        position_in_ticks=None,
        position_in_sixteenth_notes=None,
        position_in_beats=None,
        pitch=None,
        lane=None,
    ):
        if not isinstance(pattern, type(self.pattern)):
            raise CopyError('Expected a destination pattern')
        if pattern.track.type != self._track_type:
            raise CopyError(
                f'Cannot copy {self._track_type} events to {pattern.track.type} track {pattern.track.number}'
            )
        events = self._get_active_events()
        origin = resolve_ticks(
            pattern.project,
            'position',
            position_in_ticks,
            position_in_sixteenth_notes,
            position_in_beats,
            self._origin_in_ticks,
        )
        validate_integer('Paste position in ticks', origin, 0, 65535)
        if pitch is not None and self._track_type == 'DRUM':
            raise CopyError('pitch does not apply to drum hits. Use lane')
        if lane is not None and self._track_type != 'DRUM':
            raise CopyError('lane does not apply to notes. Use pitch')
        if not events:
            return EventSelection(pattern, (), origin_in_ticks=origin)
        pitch_shift = 0 if pitch is None else parse_note_number(pitch) - min(event.pitch for event in events)
        lanes = pattern.track.drum_lanes
        lane_shift = (
            0
            if lane is None
            else resolve_drum_lane(pattern.track, lane) - min(event.lane.index for event in events)
        )
        copies = []
        for event in events:
            raw = deepcopy(event.raw)
            position = event.position_in_ticks + origin - self._origin_in_ticks
            raw['position_in_ticks'] = validate_integer('Copied event position in ticks', position, 0, 65535)
            if isinstance(event, Hit):
                index = validate_integer('Destination drum lane index', event.lane.index + lane_shift, 0, len(lanes) - 1)
                Hit.pitch.check(lanes[index].note, event.transpose)
                raw['lane'] = index
            elif pitch_shift:
                raw['pitch'] = format_note_name(MidiPitch(event.pitch).transpose(pitch_shift).number)
            copies.append(type(event)(pattern, raw))
        collection = events[0]._collection
        added = [event._raw for event in copies]
        replaced = find_replaced_events([*pattern._get_pattern_events(collection), *added], added)
        growth = count_events(collection, added)
        growth.subtract(count_events(collection, replaced))
        pattern.project._check_capacity(**growth)
        stored = pattern._get_or_create_events(collection)
        stored.extend(added)
        stored.sort(key=get_position_in_ticks)
        if replaced:
            remove_events(stored, replaced)
            pattern.project._revision += 1
        identities = {id(event) for event in replaced}
        copies = [event for event in copies if id(event._raw) not in identities]
        return EventSelection(pattern, copies, origin_in_ticks=origin)

    def remove(self) -> None:
        events = self._get_active_events()
        if not events:
            return
        selected = {id(event.raw) for event in events}
        stored = events[0]._get_events()
        stored[:] = [event for event in stored if id(event) not in selected]
        if not stored:
            self.pattern._discard_events(events[0]._collection)
        self.project._revision += 1
        self._events = ()
