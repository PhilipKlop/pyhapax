from ..definitions import INITIAL_EXPRESSION_CURVES as INITIAL_EXPRESSION_CURVES
from ..storage import EventCollection
from .errors import DomainError, InvalidValueError
from .event_collections import (
    insert_event,
    remove_event,
    replace_conflicting_events,
    require_attached,
)
from .numbers import validate_integer
from .pitch import PitchName, format_note_name, get_pitch_code
from .references import PATTERNS_PER_TRACK, TRACK_COUNT
from .settings import RepeatWarning, Setting, UniqueIndex, WritePolicy
from .timing import TICKS_PER_SIXTEENTH_NOTE, convert_units, resolve_ticks
from .values import Boolean, CurveValue, IntegerRange, NamedChoice

EXPRESSION_CURVE_NAMES = tuple(INITIAL_EXPRESSION_CURVES)


class TrackEvents:
    _location = ('notes.dat tracks[]', 'drums.dat tracks[]', 'mpe.dat tracks[]', 'autom.dat tracks[]')

    track = UniqueIndex(count=TRACK_COUNT)


class PatternEvents:
    _location = ('notes.dat tracks[].patterns[]', 'drums.dat tracks[].patterns[]', 'mpe.dat tracks[].patterns[]')

    pattern = UniqueIndex(count=PATTERNS_PER_TRACK)


class PitchbendPoint:
    _location = 'mpe.dat tracks[].patterns[].notes[].curves.pitchbend.points[]'

    position = RepeatWarning(key='position_in_ticks', value_name='tick')
    value = Setting(must_be=CurveValue(0, 16383), label='pitchbend')


class TimbrePoint:
    _location = 'mpe.dat tracks[].patterns[].notes[].curves.timbre.points[]'

    position = RepeatWarning(key='position_in_ticks', value_name='tick')
    value = Setting(must_be=CurveValue(0, 127), label='timbre')


class PressurePoint:
    _location = 'mpe.dat tracks[].patterns[].notes[].curves.pressure.points[]'

    position = RepeatWarning(key='position_in_ticks', value_name='tick')
    value = Setting(must_be=CurveValue(0, 127), label='pressure')


EXPRESSION_POINTS = {'pitchbend': PitchbendPoint, 'timbre': TimbrePoint, 'pressure': PressurePoint}


class TimedEvent:
    __slots__ = ('_pattern', '_raw', '_revision')

    _stored_position = Setting(
        key='position_in_ticks', must_be=IntegerRange(0, 65535), label='Event position in ticks', write_policy=WritePolicy.CHECK_ENCODING
    )

    @property
    def pattern(self):
        return self._pattern

    def __init__(self, pattern, raw):
        self._pattern = pattern
        self._raw = raw
        self._revision = pattern.project._revision

    @property
    def raw(self):
        self._check_attached()
        return self._raw

    def _check_attached(self):
        if self._revision != self.pattern.project._revision:
            require_attached(self._raw, self._get_stored_events(), self._type_name)
            self._revision = self.pattern.project._revision

    def _get_stored_events(self):
        return self._get_events()

    @property
    def position_in_ticks(self):
        return self._stored_position

    @position_in_ticks.setter
    def position_in_ticks(self, value):
        value = TimedEvent._stored_position.accept(value)
        if self.position_in_ticks != value:
            self._move_to_tick(value)

    def _move_to_tick(self, tick):
        events = self._get_events()
        remove_event(events, self.raw, self._type_name)
        self._stored_position = tick
        insert_event(events, self.raw)

    @property
    def position_in_sixteenth_notes(self):
        return self.position_in_ticks / TICKS_PER_SIXTEENTH_NOTE

    @position_in_sixteenth_notes.setter
    def position_in_sixteenth_notes(self, value):
        self.position_in_ticks = convert_units(value, TICKS_PER_SIXTEENTH_NOTE, 'ticks')

    @property
    def position_in_beats(self):
        return self.position_in_ticks / self.pattern.project.ticks_per_beat

    @position_in_beats.setter
    def position_in_beats(self, value):
        self.position_in_ticks = convert_units(value, self.pattern.project.ticks_per_beat, 'ticks')


class NotePitch(Setting):
    def __set__(self, note, value):
        previous = note.raw[self.key]
        super().__set__(note, value)
        if previous != note.raw[self.key]:
            note._replace_conflicting_events()


class PatternEvent(TimedEvent):
    __slots__ = ()

    velocity = Setting(must_be=IntegerRange(0, 127), label='Velocity')
    chance = Setting(must_be=IntegerRange(0, 100), label='Chance in percent')
    math = Setting(must_be=NamedChoice('MATH'))
    roll = Setting(must_be=NamedChoice('ROLL'))
    length_in_ticks = Setting(must_be=IntegerRange(0, 65535), label='Event length in ticks')
    muted = Setting(must_be=Boolean(), write_policy=WritePolicy.PRESERVE_VALUE, read_as=bool)

    def _replace_conflicting_events(self):
        replace_conflicting_events(self.pattern.project, self._get_events(), [self.raw])

    def _move_to_tick(self, tick):
        super()._move_to_tick(tick)
        self._replace_conflicting_events()

    def _get_events(self):
        return self.pattern._get_pattern_events(self._collection)

    @property
    def length_in_sixteenth_notes(self):
        return self.length_in_ticks / TICKS_PER_SIXTEENTH_NOTE

    @length_in_sixteenth_notes.setter
    def length_in_sixteenth_notes(self, value):
        self.length_in_ticks = convert_units(value, TICKS_PER_SIXTEENTH_NOTE, 'ticks')

    @property
    def length_in_beats(self):
        return self.length_in_ticks / self.pattern.project.ticks_per_beat

    @length_in_beats.setter
    def length_in_beats(self, value):
        self.length_in_ticks = convert_units(value, self.pattern.project.ticks_per_beat, 'ticks')


class Note(PatternEvent):
    __slots__ = ()

    _type_name = 'note'

    _location = 'notes.dat tracks[].patterns[].notes[]'
    _collection = EventCollection.NOTES

    pitch = NotePitch(must_be=PitchName, read_as=get_pitch_code)
    infinite = Setting(must_be=Boolean(), write_policy=WritePolicy.PRESERVE_VALUE)
    note_off_velocity = Setting(must_be=IntegerRange(0, 127))

    def __repr__(self):
        return '<Note %s at %g sixteenth notes, length %g sixteenth notes, velocity %d>' % (
            self.name,
            self.position_in_sixteenth_notes,
            self.length_in_sixteenth_notes,
            self.velocity,
        )

    @property
    def name(self):
        return format_note_name(self.pitch)


class MpeNote(Note):
    __slots__ = ()

    _location = 'mpe.dat tracks[].patterns[].notes[]'
    _collection = EventCollection.MPE_NOTES

    length_in_ticks = Setting(must_be=IntegerRange(1, 65535), label='Event length in ticks')

    @property
    def curves(self):
        return {
            name: [(point['position_in_ticks'], point['value']) for point in curve['points']]
            for name, curve in self.raw['curves'].items()
        }

    def _get_expression_points(self, name):
        if self.pattern.track.type == 'AFTR' and name != 'pressure':
            raise InvalidValueError(f'AFTR tracks support only the pressure curve. Got {name!r}')
        if name not in EXPRESSION_CURVE_NAMES:
            raise InvalidValueError(f'Unknown expression curve {name!r}. Choose from {", ".join(EXPRESSION_CURVE_NAMES)}')
        return self.raw['curves'][name]['points']

    def _create_expression_point(self, name, position, value):
        return dict(
            position_in_ticks=validate_integer('Expression point position in ticks', position, 0, 65535),
            value=EXPRESSION_POINTS[name].value.accept(value),
        )

    def set_expression_point(
        self, name, value, *, position_in_ticks=None, position_in_sixteenth_notes=None, position_in_beats=None
    ):
        points = self._get_expression_points(name)
        position = resolve_ticks(
            self.pattern.project,
            'position',
            position_in_ticks,
            position_in_sixteenth_notes,
            position_in_beats,
        )
        point = self._create_expression_point(name, position, value)
        for index, current in enumerate(points):
            if current['position_in_ticks'] == position:
                points[index] = point
                return
            if current['position_in_ticks'] > position:
                self.pattern.project._check_capacity(curve_points=1)
                points.insert(index, point)
                return
        self.pattern.project._check_capacity(curve_points=1)
        points.append(point)

    def set_expression_curve(self, name, points, *, unit: str = 'ticks') -> None:
        current = self._get_expression_points(name)
        multipliers = {
            'ticks': 1,
            'sixteenth_notes': TICKS_PER_SIXTEENTH_NOTE,
            'beats': self.pattern.project.ticks_per_beat,
        }
        if unit not in multipliers:
            raise InvalidValueError(f'unit must be ticks, sixteenth_notes or beats. Got {unit!r}')
        replacement = [
            self._create_expression_point(name, convert_units(position, multipliers[unit], 'ticks'), value)
            for position, value in points
        ]
        ticks = [point['position_in_ticks'] for point in replacement]
        for previous, tick in zip(ticks, ticks[1:]):
            if previous >= tick:
                raise InvalidValueError(
                    f'{name} point at tick {tick} must be later than the previous point at tick {previous}'
                )
        self.pattern.project._check_capacity(curve_points=len(replacement) - len(current))
        current[:] = replacement

    def remove_expression_point(
        self, name, position_in_ticks=None, *, position_in_sixteenth_notes=None, position_in_beats=None
    ):
        position_in_ticks = resolve_ticks(
            self.pattern.project,
            'position',
            position_in_ticks,
            position_in_sixteenth_notes,
            position_in_beats,
        )
        points = self._get_expression_points(name)
        validate_integer('Expression point position in ticks', position_in_ticks, 0, 65535)
        for index, point in enumerate(points):
            if point['position_in_ticks'] == position_in_ticks:
                del points[index]
                return
        raise DomainError(f'The {name} curve has no point at tick {position_in_ticks}')
