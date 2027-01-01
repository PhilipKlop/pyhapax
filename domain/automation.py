from copy import deepcopy

from .destinations import DESTINATION_LABELS as DESTINATION_LABELS
from .destinations import (
    Destination,
    DestinationValue,
    DestinationValueRole,
    EffectTrack,
    RepeatedDestinationWarning,
    get_effect_track,
)
from .errors import CapacityError, CopyError, DomainError, InvalidValueError
from .event_collections import (
    insert_event,
    remove_event,
    require_attached,
    resolve_index,
)
from .events import TimedEvent
from .numbers import require_iterable
from .settings import RepeatWarning, Setting
from .timing import resolve_ticks
from .values import NamedChoice, Switch

MAX_LANES_PER_TRACK = 64


def create_lane(destination):
    return {
        'destination': deepcopy(destination),
        'default': None,
        'row_values': None,
        'patterns': [
            dict(muted=False, interpolate=True, locked=False, max_rate='48PPQN', points=[]) for _ in range(17)
        ],
    }


def get_lane_list(track):
    return track.project._data.get_or_create_lanes(track.index)


def resolve_copy_destination(lane, target_track):
    destination = lane.raw['destination']
    if destination['type'] != 'FX':
        return destination
    source = get_effect_track(lane.track, destination)
    target = target_track if source is lane.track else get_effect_track(target_track, destination)
    return resolve_effect_destination(destination, source, target)


def find_effect_by_id(track, effect_id):
    for effect in track.effects:
        if effect.raw['effect_id'] == effect_id:
            return effect
    raise CopyError(f'Track {track.number} has no effect with ID {effect_id}')


def resolve_effect_destination(destination, source_track, target_track):
    effect_id = destination['effect_id']
    source = find_effect_by_id(source_track, effect_id)
    target = find_effect_by_id(target_track, effect_id)
    if target.type != source.type:
        raise CopyError(f'Effect {effect_id} on track {target_track.number} is {target.type}, expected {source.type}')
    parameter_index = destination['parameter_index']
    if not any(parameter['index'] == parameter_index for parameter in target.raw['parameters']):
        raise CopyError(f'{target.type} on track {target_track.number} has no parameter_index {parameter_index}')
    return dict(destination, track=target_track.index)


def format_repeated_lane(lane):
    return f'Track {lane.track.number} has more than one automation lane for {lane.name}'


def describe_destination(destination):
    if destination['type'] == 'CC':
        return 'CC %d' % destination['number']
    if destination['type'] == 'NRPN':
        return 'NRPN %d:%d (%d-bit)' % (destination['msb'], destination['lsb'], destination['bits'])
    return str(destination['type'])


def get_destination_name(track, destination):
    destination_type = destination['type']
    if destination_type == 'FX':
        for effect in get_effect_track(track, destination).effects:
            if effect.raw['effect_id'] == destination['effect_id']:
                for parameter in effect.raw['parameters']:
                    if parameter['index'] == destination['parameter_index']:
                        return f"{effect.type} {parameter['name'].strip()}"
    if destination_type in ('CV IN', 'CV OUT', 'VOID'):
        return f"{destination_type} {destination['number']}"
    if destination_type == 'CC PAIR':
        return f"CC PAIR {destination['first_number']}:{destination['second_number']}"
    if destination_type == 'POLY AFTERTOUCH':
        return f"{destination_type} {destination['key']}"
    return describe_destination(destination)


def copy_automation(source, target):
    if source.track is target.track:
        for lane in target.track.automation_lanes:
            patterns = lane.raw['patterns']
            patterns[target.index] = deepcopy(patterns[source.index])
        return
    identify_destination = target.project._panel.identify_destination
    existing = target.track.automation_lanes
    targets = {}
    for lane in existing:
        key = identify_destination(lane.raw['destination'])
        if key in targets:
            raise CopyError(format_repeated_lane(lane))
        targets[key] = lane.raw
    additions = []
    replacements = {}
    for lane in source.track.automation_lanes:
        destination = resolve_copy_destination(lane, target.track)
        key = identify_destination(destination)
        if key in replacements:
            raise CopyError(format_repeated_lane(lane))
        if key not in targets:
            targets[key] = create_lane(destination)
            additions.append(targets[key])
        replacements[key] = deepcopy(lane.raw['patterns'][source.index])
    lane_count = len(existing) + len(additions)
    if lane_count > MAX_LANES_PER_TRACK:
        raise CapacityError(
            f'Track {target.track.number} exceeds the maximum of {MAX_LANES_PER_TRACK} automation lanes '
            f'({lane_count} requested)'
        )
    if additions:
        get_lane_list(target.track).extend(additions)
    for key, lane in targets.items():
        if key in replacements:
            lane['patterns'][target.index] = replacements[key]
        else:
            lane['patterns'][target.index]['points'].clear()


class LanePattern:
    _location = 'autom.dat tracks[].lanes[].patterns[]'

    interpolate = Setting(must_be=Switch(254))
    locked = Setting(must_be=Switch(254))
    muted = Setting(must_be=Switch(255))
    max_rate = Setting(must_be=NamedChoice('MAX_RATES'), label='automation rate')


class AutomationLane:
    __slots__ = ('_track', '_raw')

    _location = 'autom.dat tracks[].lanes[]'

    _destination = Destination(key='destination', effects_on=EffectTrack.NAMED, parameter_must_exist=True)
    _repeated_destination = RepeatedDestinationWarning(destination=_destination)
    _default = DestinationValue(key='default', destination=_destination, role=DestinationValueRole.LANE_DEFAULT)
    _row_values = DestinationValue(
        key='row_values', destination=_destination, role=DestinationValueRole.ROW, in_list=True
    )

    @property
    def track(self):
        return self._track

    def __init__(self, track, raw):
        self._track = track
        self._raw = raw

    def __repr__(self):
        return '<Automation lane %s>' % self.destination

    @property
    def raw(self):
        lanes = self.track.project._data.get_lanes(self.track.index)
        return require_attached(self._raw, lanes, 'automation lane')

    @property
    def name(self):
        return get_destination_name(self.track, self.raw['destination'])

    @property
    def destination(self):
        return describe_destination(self.raw['destination'])

    @property
    def row_values(self):
        values = self.raw['row_values']
        return None if values is None else tuple(values)

    @row_values.setter
    def row_values(self, values):
        if values is None:
            self.raw['row_values'] = None
            return
        rows = [
            self._row_values.accept(self.track, self.raw['destination'], value)
            for value in require_iterable('automation pad values', values)
        ]
        if len(rows) != 8:
            raise InvalidValueError(f'row_values must have 8 values, got {len(rows)}')
        self.raw['row_values'] = rows

    def set_destination(self, destination_type: str, **fields) -> None:
        destination = self.track._resolve_lane_destination(destination_type, fields)
        self.track._check_lane_destination(destination, excluding=self.raw)
        if self.default is not None:
            self._default.accept(self.track, destination, self.default)
        for value in self.row_values or ():
            self._row_values.accept(self.track, destination, value)
        for settings in self.raw['patterns']:
            for point in settings['points']:
                AutomationPoint._value.accept(self.track, destination, point['value'])
        self.raw['destination'] = destination

    def copy_to(self, track):
        destination = resolve_copy_destination(self, track)
        track._check_lane_destination(destination)
        track.project._check_capacity(
            automation_points=sum(len(pattern['points']) for pattern in self.raw['patterns'])
        )
        raw = deepcopy(self.raw)
        raw['destination'] = deepcopy(destination)
        get_lane_list(track).append(raw)
        return AutomationLane(track, raw)

    @property
    def default(self):
        return self.raw['default']

    @default.setter
    def default(self, value):
        self.raw['default'] = (
            None if value is None else self._default.accept(self.track, self.raw['destination'], value)
        )

    def _get_pattern(self, pattern):
        return self.track.patterns[resolve_index(self.track.patterns, pattern, 'pattern')]

    def _get_settings(self, pattern):
        return self.raw['patterns'][self._get_pattern(pattern).index]

    def get_settings(self, pattern):
        return {key: value for key, value in self._get_settings(pattern).items() if key != 'points'}

    def set_settings(self, pattern, *, interpolate=None, muted=None, locked=None, max_rate=None):
        changes = {
            setting.key: setting.accept(value)
            for setting, value in (
                (LanePattern.interpolate, interpolate),
                (LanePattern.muted, muted),
                (LanePattern.locked, locked),
                (LanePattern.max_rate, max_rate),
            )
            if value is not None
        }
        self._get_settings(pattern).update(changes)

    def _get_editable_points(self, pattern):
        settings = self._get_settings(pattern)
        if settings['locked']:
            raise DomainError(f'The automation of {self.name} in pattern {self._get_pattern(pattern).number} is locked')
        return settings['points']

    def get_points(self, pattern):
        pattern = self._get_pattern(pattern)
        return tuple(AutomationPoint(self, pattern, point) for point in self._get_settings(pattern)['points'])

    def add_point(
        self,
        pattern,
        *,
        value,
        position_in_ticks=None,
        position_in_sixteenth_notes=None,
        position_in_beats=None,
    ):
        pattern = self._get_pattern(pattern)
        position = resolve_ticks(
            self.track.project, 'position', position_in_ticks, position_in_sixteenth_notes, position_in_beats
        )
        point = dict(
            position_in_ticks=AutomationPoint._stored_position.accept(position),
            value=AutomationPoint._value.accept(self.track, self.raw['destination'], value),
        )
        points = self._get_editable_points(pattern)
        self.track.project._check_capacity(automation_points=1)
        insert_event(points, point)
        return AutomationPoint(self, pattern, point)

    def remove_point(self, point):
        if not isinstance(point, AutomationPoint) or point.lane.raw is not self.raw:
            raise InvalidValueError('Expected a point from this lane')
        remove_event(self._get_editable_points(point.pattern), point.raw, point._type_name)
        self.track.project._revision += 1

    def clear_points(self, pattern):
        self._get_editable_points(pattern).clear()
        self.track.project._revision += 1

    def copy_points(self, source, target):
        points = self._get_settings(source)['points']
        target = self._get_pattern(target)
        for point in points:
            if point['position_in_ticks'] >= target.length_in_ticks:
                raise CopyError(
                    f'Automation point at tick {point["position_in_ticks"]} is outside pattern {target.number} '
                    f'({target.length_in_ticks} ticks)'
                )
        current = self._get_editable_points(target)
        self.track.project._check_capacity(automation_points=len(points) - len(current))
        current[:] = deepcopy(points)
        self.track.project._revision += 1


class AutomationPoint(TimedEvent):
    __slots__ = ('_lane',)

    _location = 'autom.dat tracks[].lanes[].patterns[].points[]'
    _type_name = 'automation point'

    _repeated_position = RepeatWarning(key='position_in_ticks', value_name='tick')
    _value = DestinationValue(key='value', destination=AutomationLane._destination, role=DestinationValueRole.POINT)

    @property
    def lane(self):
        return self._lane

    def __init__(self, lane, pattern, raw):
        super().__init__(pattern, raw)
        self._lane = lane

    def __repr__(self):
        return '<Point %d at %g sixteenth notes>' % (self.value, self.position_in_sixteenth_notes)

    def _get_stored_events(self):
        return self.lane._get_settings(self.pattern)['points']

    def _get_events(self):
        return self.lane._get_editable_points(self.pattern)

    @property
    def value(self):
        return self.raw['value']

    @value.setter
    def value(self, value):
        self._get_events()
        self.raw['value'] = self._value.accept(self.lane.track, self.lane.raw['destination'], value)
