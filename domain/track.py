from copy import deepcopy

from ..storage import EventCollection
from . import routing
from .automation import (
    MAX_LANES_PER_TRACK,
    AutomationLane,
    create_lane,
    get_destination_name,
    get_lane_list,
    resolve_effect_destination,
)
from .destinations import get_effect_track
from .drums import DrumLane, Hit
from .effects import Effect, create_effect, iter_destinations, iter_destinations_on_any_track, remove_effect
from .errors import (
    CapacityError,
    CopyError,
    DomainError,
    InvalidValueError,
)
from .event_collections import remove_event, resolve_index
from .memory import count_project_events
from .modulation import MatrixRow, resolve_destination
from .names import find_by_name
from .numbers import validate_integer
from .pattern import Pattern
from .references import DRUM_LANE_COUNT, PATTERNS_PER_TRACK
from .routing import MIDI_OUTPUT
from .track_settings import MAX_INSTRUMENT_DEFAULTS, InstrumentDefault, TrackSettings
from .track_types import AFTR, DRUM, MPE, POLY, TRACK_TYPES
from .values import Switch


class Track(TrackSettings):
    __slots__ = ('_project', '_index', '_patterns', '_channel_before_mpe')

    @property
    def project(self):
        return self._project

    @property
    def index(self):
        return self._index

    @property
    def patterns(self):
        return self._patterns

    def __init__(self, project, index):
        self._project = project
        self._index = index
        self._channel_before_mpe = 1
        self._patterns = tuple(Pattern(self, pattern_index) for pattern_index in range(PATTERNS_PER_TRACK))

    @property
    def raw(self) -> dict:
        return self.project.raw['tracks'][self.index]

    def __repr__(self):
        return '<Track %d %s %s>' % (self.number, self.type, self.display_name)

    @property
    def number(self):
        return self.index + 1

    @property
    def type(self):
        return self.raw['track_type']

    @property
    def display_name(self):
        return self.name or 'TRACK %d' % self.number

    @property
    def output(self):
        output = self.raw['output']
        if output['type'] == MIDI_OUTPUT:
            described = {'port': output['port'], 'channel': None if self.type == MPE else output['channel']}
            if 'cable' in output:
                described['cable'] = output['cable']
            if self.type == MPE:
                described['mpe_zone'] = (output['zone'], output['member_channels'])
            return described
        return {output['type']: output['number']}

    @property
    def input(self):
        inputs = self.raw['input']
        source = inputs['mpe' if self.type == MPE else 'poly']
        if isinstance(source, dict) and self.type != MPE:
            return dict(source, channel=inputs['channel'])
        return deepcopy(source)

    @property
    def channel(self):
        output = self.raw['output']
        return output['channel'] if output['type'] == MIDI_OUTPUT and self.type != MPE else None

    @property
    def current_pattern(self):
        index = self.raw['current_pattern']
        if index == PATTERNS_PER_TRACK:
            raise InvalidValueError(
                f'The current pattern of track {self.number} is SNAPSHOT. current_pattern returns patterns 1 to 16 only'
            )
        return self.patterns[validate_integer('Current pattern', index, 0, len(self.patterns) - 1)]

    @property
    def drum_lanes(self):
        return tuple(DrumLane(self, lane_index) for lane_index in range(DRUM_LANE_COUNT))

    @property
    def automation_lanes(self):
        lanes = self.project._data.get_lanes(self.index)
        return tuple(AutomationLane(self, lane) for lane in lanes)

    def copy_from(self, source):
        if not isinstance(source, Track):
            raise CopyError('Expected a source track')
        if self is source:
            return
        self._check_effect_references_before_copy(source)
        drum_track = source if source.type == DRUM else self
        try:
            drum_track._check_drum_pitches(source.drum_lanes)
        except DomainError as error:
            raise CopyError(f'Cannot copy drum lane settings. {error}') from error
        collection = {
            POLY: EventCollection.NOTES,
            DRUM: EventCollection.HITS,
            MPE: EventCollection.MPE_NOTES,
            AFTR: EventCollection.MPE_NOTES,
        }[source.type]
        incoming = count_project_events(source.project._data, source.index, collection=collection)
        outgoing = count_project_events(self.project._data, self.index, collection=collection)
        self.project._check_capacity(**(incoming - outgoing))
        replacement = dict(deepcopy(source.raw), number=self.index, muted=True)
        effects = replacement['effects']
        for field in ('tr16_transpose', 'follow_tr16_transpose'):
            if field not in self.raw['effects']:
                effects.pop(field, None)
            else:
                effects.setdefault(field, self.raw['effects'][field])
        self.project._revision += 1
        self.project.raw['tracks'][self.index] = replacement
        self._channel_before_mpe = source._channel_before_mpe
        self.project.raw['track_lists'][self.index] = deepcopy(
            source.project.raw['track_lists'][source.index]
        )
        self.project._data.replace_track_events(self.index, source.project._data, source.index, collection)
        for destination in iter_destinations(self):
            if isinstance(destination, dict) and destination.get('type') == 'FX':
                destination['track'] = self.index
        routing.update_mpe_zones(self.project)

    def _check_effect_references_before_copy(self, source):
        for destination in iter_destinations_on_any_track(source):
            if destination['type'] == 'FX':
                effect_track = get_effect_track(source, destination)
                resolve_effect_destination(destination, effect_track, source)
        for owner in self.project.tracks:
            if owner is self:
                continue
            destinations = list(iter_destinations_on_any_track(owner))
            destinations.extend(owner.raw['effects']['assign'].values())
            for destination in destinations:
                if destination and destination['type'] == 'FX' and destination['track'] == self.index:
                    raise CopyError(
                        f'Track {owner.number} has an automation lane, assignment or instrument default with an effect of '
                        f'track {self.number} as the destination'
                    )

    def _check_drum_pitches(self, lanes):
        for pattern in self.patterns:
            for hit in pattern.hits:
                index = validate_integer('Drum lane', hit.lane.index, 0, len(lanes) - 1)
                try:
                    Hit.pitch.check(lanes[index].note, hit.transpose)
                except InvalidValueError as error:
                    raise InvalidValueError(
                        f'Invalid pitch in pattern {pattern.number}, lane {index + 1}. {error}'
                    ) from error

    def set_type(self, track_type):
        if track_type not in TRACK_TYPES:
            raise InvalidValueError(f'Unknown track type {track_type!r}. Choose POLY, DRUM, AFTR or MPE')
        if self.type == track_type:
            return
        if track_type == DRUM:
            self._check_drum_pitches(self.drum_lanes)
        output = self.raw['output']
        if track_type == MPE:
            self._channel_before_mpe = output['channel']
            output['channel'] = 1
        elif self.type == MPE:
            output['channel'] = self._channel_before_mpe
        self.raw['track_type'] = track_type
        self.raw.pop('poly_aftertouch', None)
        routing.update_mpe_zones(self.project)

    def set_midi_output(self, port, channel=None, *, cable=None):
        routing.set_midi_output(self, port, channel, cable=cable)

    def set_midi_input(self, port, channel=None, *, cable=None):
        routing.set_midi_input(self, port, channel, cable=cable)

    def set_mpe_zone(self, zone, member_channels):
        if self.type != MPE:
            raise InvalidValueError(f'Track {self.number} is a {self.type} track. Only MPE tracks have zones')
        if zone not in ('LOWER', 'UPPER'):
            raise InvalidValueError(f'Unknown MPE zone {zone!r}. Choose LOWER or UPPER')
        validate_integer('Member channels', member_channels, 1, 15)
        routing.update_mpe_zones(self.project)
        for output in self.project.raw['outputs']:
            if routing.identify_port(output) == routing.identify_port(self.raw['output']):
                output.update(zone=zone, member_channels=member_channels)
        routing.update_mpe_zones(self.project)

    @property
    def pattern_muted(self) -> bool | int:
        return self.project.raw['pattern_muted'][self.index]

    @pattern_muted.setter
    def pattern_muted(self, muted: bool | int) -> None:
        self.project.raw['pattern_muted'][self.index] = Switch().accept('pattern_muted', muted)

    def _reset_step_page(self):
        self.raw['step_page'] = 0
        if self.new_note_length_in_ticks > self.current_pattern.length_in_ticks:
            self.new_note_length_in_ticks = self.current_pattern.length_in_ticks

    def select_snapshot(self):
        self.raw['current_pattern'] = PATTERNS_PER_TRACK
        self.raw['step_page'] = 0
        for effect in self.effects:
            effect._refresh_parameters()

    def select_pattern(self, pattern):
        self.raw['current_pattern'] = resolve_index(self.patterns, pattern, 'pattern')
        self._reset_step_page()
        for effect in self.effects:
            effect._refresh_parameters()

    @property
    def matrix_rows(self):
        return tuple(MatrixRow(self, index) for index in range(4))

    @property
    def assignments(self):
        slots = self.raw['effects']['assign']
        return tuple(deepcopy(slots.get(str(index))) for index in range(8))

    def set_assignment(self, index: int, destination_type: str | None, **fields) -> None:
        key = str(validate_integer('ASSIGN index', index, 0, 7))
        destination = resolve_destination(self, destination_type, fields)
        slots = self.raw['effects']['assign']
        if destination is None:
            slots.pop(key, None)
        else:
            slots[key] = destination

    @property
    def instrument_defaults(self):
        return deepcopy(self.project.raw['track_lists'][self.index])

    def set_instrument_default(self, destination_type: str, value: int | str | None, **fields) -> None:
        destination = resolve_destination(self, destination_type, fields, any_track=True)
        if destination is None:
            raise InvalidValueError('Specify an instrument destination')
        identify_destination = self.project._panel.identify_destination
        key = identify_destination(destination)
        entries = self.project.raw['track_lists'][self.index]
        if value is not None:
            value = InstrumentDefault.value.accept(self, destination, value)
        for index, entry in enumerate(entries):
            if identify_destination(entry['destination']) == key:
                if value is None:
                    del entries[index]
                else:
                    entry['value'] = value
                return
        if value is None:
            raise DomainError(
                f'Track {self.number} has no instrument default for {get_destination_name(self, destination)}'
            )
        if len(entries) >= MAX_INSTRUMENT_DEFAULTS:
            raise CapacityError(
                f'Track {self.number} exceeds the maximum of {MAX_INSTRUMENT_DEFAULTS} instrument defaults '
                f'({len(entries) + 1} requested)'
            )
        entries.append(dict(destination=destination, value=value))

    def get_lane_by_name(self, name):
        return find_by_name(self.drum_lanes, name, 'drum lane')

    def add_cc_automation_lane(self, number):
        return self.add_automation_lane('CC', number=number)

    def add_automation_lane(self, destination_type, **fields):
        return self._add_automation_lane(self._resolve_lane_destination(destination_type, fields))

    def _resolve_lane_destination(self, destination_type, fields):
        destination = resolve_destination(self, destination_type, fields, any_track=True)
        if destination is None:
            raise InvalidValueError('Specify a lane destination')
        return destination

    def get_automation_lane_by_name(self, name):
        return find_by_name(self.automation_lanes, name, 'automation lane')

    def get_effect_by_name(self, name):
        return find_by_name(self.effects, name, 'effect')

    def _check_lane_destination(self, destination, excluding=None):
        lanes = self.automation_lanes
        if excluding is None and len(lanes) >= MAX_LANES_PER_TRACK:
            raise CapacityError(
                f'Track {self.number} exceeds the maximum of {MAX_LANES_PER_TRACK} automation lanes '
                f'({len(lanes) + 1} requested)'
            )
        identify_destination = self.project._panel.identify_destination
        key = identify_destination(destination)
        if any(
            lane.raw is not excluding and identify_destination(lane.raw['destination']) == key
            for lane in lanes
        ):
            raise DomainError(
                f'Track {self.number} already has an automation lane for {get_destination_name(self, destination)}'
            )

    def _add_automation_lane(self, destination):
        self._check_lane_destination(destination)
        raw = create_lane(destination)
        get_lane_list(self).append(raw)
        return AutomationLane(self, raw)

    def remove_automation_lane(self, lane):
        if not isinstance(lane, AutomationLane) or lane.track is not self:
            raise InvalidValueError('Expected an automation lane from this track')
        lanes = self.project._data.get_lanes(self.index)
        remove_event(lanes, lane.raw, 'automation lane')
        self.project._revision += 1
        self.project._data.discard_empty_lane_group(self.index)

    @property
    def effects(self):
        slots = self.raw['effects']['slots']
        return tuple(Effect(self, slots[key]) for key in sorted(slots, key=int))

    def remove_effect(self, effect, *, remove_references=False):
        remove_effect(self, effect, remove_references=remove_references)

    def add_effect(self, effect_type):
        return create_effect(self, effect_type)
