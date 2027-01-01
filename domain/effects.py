from copy import deepcopy

from ..definitions import RELEASE
from .automation import resolve_effect_destination
from .destinations import Destination, EffectTrack
from .effect_parameters import EFFECT_PARAMETERS
from .errors import (
    CapacityError,
    CopyError,
    DetachedObjectError,
    DomainError,
    InvalidValueError,
    NameLookupError,
)
from .event_collections import require_attached, resolve_index
from .modulation import resolve_destination
from .numbers import validate_integer
from .values import validate_boolean

EFFECTS_PER_TRACK = 7


def iter_modulation_routes(track):
    for effect in track.effects:
        if 'destination' in effect.raw:
            yield effect.raw
        yield from effect.raw.get('rows', [])


def iter_destinations(track):
    yield from track.raw['effects']['assign'].values()
    for route in iter_modulation_routes(track):
        yield route.get('destination')
    yield from iter_destinations_on_any_track(track)


def iter_destinations_on_any_track(track):
    for lane in track.automation_lanes:
        yield lane.raw['destination']
    for entry in track.project.raw['track_lists'][track.index]:
        yield entry['destination']


def remove_effect(track, effect, *, remove_references=False):
    validate_boolean(remove_references, 'remove_references')
    if not isinstance(effect, Effect) or effect.track is not track or effect.slot == 0:
        raise InvalidValueError('Expected an effect from slots 1 to 7 on this track')

    identifier = effect.raw['effect_id']

    def targets_effect(destination):
        return (
            isinstance(destination, dict)
            and destination.get('type') == 'FX'
            and destination['effect_id'] == identifier
        )

    lanes = [
        lane for owner in track.project.tracks for lane in owner.automation_lanes
        if targets_effect(lane.raw['destination']) and lane.raw['destination']['track'] == track.index
    ]
    assignments = [
        (owner.raw['effects']['assign'], key)
        for owner in track.project.tracks
        for key, destination in owner.raw['effects']['assign'].items()
        if targets_effect(destination) and track.index in (owner.index, destination['track'])
    ]
    routes = [route for route in iter_modulation_routes(track) if targets_effect(route.get('destination'))]
    defaults = [
        (entries, entry)
        for entries in track.project.raw['track_lists']
        for entry in entries
        if targets_effect(entry['destination']) and entry['destination']['track'] == track.index
    ]
    reference_count = sum(map(len, (lanes, assignments, routes, defaults)))
    if reference_count and not remove_references:
        raise DomainError(
            f'{effect.type} in slot {effect.slot} is the destination of {reference_count} automation lanes, assignments, '
            'MATRIX routes or instrument defaults. Use remove_references=True to delete the effect and these references'
        )
    for lane in lanes:
        lane.track.remove_automation_lane(lane)
    for slots, key in assignments:
        del slots[key]
    for route in routes:
        route['destination'] = None
    for entries, entry in defaults:
        entries[:] = [other for other in entries if other is not entry]
    del track.raw['effects']['slots'][str(effect.slot)]


def create_effect(track, effect_type, *, slot=None, source_id=None):
    defaults = RELEASE['effect_parameter_defaults']
    if not isinstance(effect_type, str) or effect_type not in defaults or effect_type == 'MATRIX':
        if effect_type == 'MATRIX':
            raise InvalidValueError('Every track already has a MATRIX in slot 0')
        choices = ', '.join(name for name in defaults if name != 'MATRIX')
        raise InvalidValueError(f'Unknown effect {effect_type!r}. Choose from {choices}')
    slots = track.raw['effects']['slots']
    identifiers = {effect['effect_id'] for effect in slots.values()}
    if slot is None:
        slot = next((str(number) for number in range(1, 8) if str(number) not in slots), None)
    else:
        slot = str(validate_integer('Effect slot', slot, 1, 7))
        if slot in slots:
            raise CopyError(f'Effect slot {slot} already contains {slots[slot]["type"]}. Choose an empty slot')
    identifiers.add(source_id)
    identifier = next((number for number in range(1, 8) if number not in identifiers), None)
    if slot is None:
        raise CapacityError(
            f'Track {track.number} exceeds the maximum of {EFFECTS_PER_TRACK} effects ({EFFECTS_PER_TRACK + 1} requested)'
        )
    if identifier is None:
        raise CapacityError(f'No effect_id from 1 to {EFFECTS_PER_TRACK} is free on track {track.number}')
    parameters = [
        dict(index=index, name=name, value=default, current=default, pattern_locks={})
        for name, index, default in defaults[effect_type]
    ]
    raw = dict(effect_id=identifier, type=effect_type, muted=False, parameters=parameters)
    if effect_type in ('LFO', 'ENV'):
        raw['destination'] = None
    slots[slot] = raw
    return Effect(track, raw)


class Effect:
    __slots__ = ('_track', '_raw')

    _location = 'project.dat tracks[].effects.slots{}'

    _parameters = EFFECT_PARAMETERS
    _destination = Destination(key='destination', effects_on=EffectTrack.OWN)

    @property
    def track(self):
        return self._track

    def __init__(self, track, raw):
        self._track = track
        self._raw = raw

    @property
    def raw(self):
        return require_attached(self._raw, self.track.raw['effects']['slots'].values(), 'effect')

    @property
    def slot(self):
        for slot, raw in self.track.raw['effects']['slots'].items():
            if raw is self._raw:
                return int(slot)
        raise DetachedObjectError('This effect is no longer on the track')

    @property
    def name(self):
        return self.type

    @property
    def muted(self):
        return bool(self.raw['muted'])

    @muted.setter
    def muted(self, value):
        _, parameter = self._find_parameter('ON/OFF')
        enabled = int(not validate_boolean(value, 'muted'))
        current = str(self.track.raw['current_pattern'])
        if current in parameter['pattern_locks']:
            parameter['pattern_locks'][current] = enabled
        else:
            parameter['value'] = enabled
        self._refresh_parameters()

    def move_to(self, slot):
        slot = validate_integer('Effect slot', slot, 1, 7)
        previous = self.slot
        if previous == 0:
            raise InvalidValueError('MATRIX stays in slot 0')
        slots = self.track.raw['effects']['slots']
        step = 1 if slot > previous else -1
        for position in range(previous, slot, step):
            following = slots.get(str(position + step))
            if following is None:
                slots.pop(str(position), None)
            else:
                slots[str(position)] = following
        slots[str(slot)] = self._raw

    def duplicate(self):
        return self.copy_to(self.track)

    def copy_to(self, track, *, slot=None):
        if not isinstance(track, type(self.track)):
            raise CopyError('Expected a destination track')
        if self.slot == 0:
            raise CopyError('A track has only one MATRIX')
        raw = deepcopy(self.raw)
        destination = raw.get('destination')
        if destination and destination['type'] == 'FX' and track is not self.track:
            raw['destination'] = resolve_effect_destination(destination, self.track, track)
        duplicate = create_effect(track, self.type, slot=slot, source_id=raw['effect_id'])
        raw['effect_id'] = duplicate.raw['effect_id']
        duplicate.raw.update(raw)
        duplicate._refresh_parameters()
        return duplicate

    @property
    def type(self):
        return self.raw['type']

    @property
    def parameter_names(self):
        return tuple(parameter['name'] for parameter in self.raw['parameters'])

    def _find_parameter(self, name):
        if isinstance(name, str):
            for offset, parameter in enumerate(self.raw['parameters']):
                if parameter['name'].split() == name.split():
                    return offset, parameter
        raise NameLookupError(f'{self.type} has no parameter named {name!r}. Choose from {", ".join(self.parameter_names)}')

    def _resolve_value(self, offset, value):
        name = self.parameter_names[offset]
        minimum, maximum = self._parameters.get_limits(self.type, offset)
        if self.type == 'LFO' and name == 'WAVEFOR' and value == 'FLAT':
            return 5
        if isinstance(value, str):
            label, separator, suffix = value.rpartition(' [')
            if separator and suffix.endswith(']') and len(suffix) <= 6 and suffix[:-1].isdecimal():
                number = validate_integer(f'{self.type} {name}', int(suffix[:-1]), minimum, maximum)
                expected_label = self._format_label(offset, number)
                if expected_label != label:
                    raise InvalidValueError(
                        f'{self.type} {name} {value} does not match. The label of {number} is {expected_label}'
                    )
                return number
            try:
                value = self.track.project._panel.parse_parameter(self.type, offset, value)
            except (ValueError, IndexError, KeyError, OverflowError) as error:
                raise InvalidValueError(f'Unknown {self.type} {name} value {value!r}. Use the name the Hapax shows or an integer from {minimum} to {maximum}') from error
        return validate_integer(f'{self.type} {name}', value, minimum, maximum)

    def parse_parameter_value(self, name: str, value: str) -> int:
        offset, _ = self._find_parameter(name)
        return self._resolve_value(offset, value)

    def get_parameter(self, name, *, pattern=None):
        _, parameter = self._find_parameter(name)
        if pattern is None:
            return parameter['value']
        index = resolve_index(self.track.patterns, pattern, 'pattern')
        return parameter['pattern_locks'].get(str(index), parameter['value'])

    def is_parameter_active(self, name, *, pattern=None):
        offset, _ = self._find_parameter(name)
        parameters = self.raw['parameters']
        if pattern is not None:
            key = str(resolve_index(self.track.patterns, pattern, 'pattern'))
            parameters = [
                dict(parameter, value=parameter['pattern_locks'].get(key, parameter['value']))
                for parameter in parameters
            ]
        context = dict(
            effect=self.type,
            parameter=offset,
            slot={'parameters': parameters},
            track=self.track.raw,
            project=self.track.project.raw,
        )
        return self.track.project._panel.is_parameter_active(context)

    @property
    def destination(self):
        return deepcopy(self.raw.get('destination'))

    def set_destination(self, destination_type: str | None, **fields) -> None:
        if self.type not in ('LFO', 'ENV'):
            raise InvalidValueError(f'{self.type} has no destination. Only LFO and ENV have a destination')
        destination = resolve_destination(self.track, destination_type, fields)
        self.raw['destination'] = destination

    def _create_destination(self, name):
        _, parameter = self._find_parameter(name)
        return dict(
            type='FX',
            project='A',
            track=self.track.index,
            effect_id=self.raw['effect_id'],
            parameter_index=parameter['index'],
        )

    def add_automation_lane(self, name):
        return self.track._add_automation_lane(self._create_destination(name))

    def get_parameter_values(self, name: str) -> range:
        offset, _ = self._find_parameter(name)
        minimum, maximum = self._parameters.get_limits(self.type, offset)
        return range(minimum, maximum + 1)

    def _format_label(self, offset, value):
        limits = RELEASE['effect_parameter_panel_ranges'][self.type][offset]
        if not limits['from'] <= value <= limits['to']:
            if self.type == 'LFO' and self.parameter_names[offset] == 'WAVEFOR' and value == 5:
                return 'FLAT'
            return str(value)
        try:
            return self.track.project._panel.format_parameter(self.type, offset, value)
        except ValueError as error:
            raise InvalidValueError(f'{self.type} {self.parameter_names[offset]} {value} has no name on the Hapax') from error

    def format_parameter_value(self, name: str, value: int, *, panel_only: bool = False) -> str:
        offset, _ = self._find_parameter(name)
        value = self._resolve_value(offset, value)
        label = self._format_label(offset, value)
        if validate_boolean(panel_only, 'panel_only'):
            return label
        try:
            if self._resolve_value(offset, label) == value:
                return label
        except InvalidValueError:
            pass
        return f'{label} [{value}]'

    def set_parameter(self, name, value):
        offset, parameter = self._find_parameter(name)
        parameter['value'] = self._resolve_value(offset, value)
        self._refresh_parameters()

    def lock_parameter(self, pattern, name, value):
        index = resolve_index(self.track.patterns, pattern, 'pattern')
        offset, parameter = self._find_parameter(name)
        parameter['pattern_locks'][str(index)] = self._resolve_value(offset, value)
        self._refresh_parameters()

    def unlock_parameter(self, pattern, name):
        index = resolve_index(self.track.patterns, pattern, 'pattern')
        _, parameter = self._find_parameter(name)
        parameter['pattern_locks'].pop(str(index), None)
        self._refresh_parameters()

    def _refresh_parameters(self):
        current = str(self.track.raw['current_pattern'])
        for parameter in self.raw['parameters']:
            parameter['current'] = parameter['pattern_locks'].get(current, parameter['value'])
            if parameter['index'] == 255:
                self.raw['muted'] = parameter['current'] == 0
