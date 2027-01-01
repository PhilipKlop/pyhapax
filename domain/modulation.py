from copy import deepcopy

from .destinations import (
    DESTINATION_PARTS,
    Destination,
    EffectTrack,
    create_destination,
    describe_field_problems,
)
from .errors import InvalidValueError
from .references import INVALID_MATRIX_DESTINATIONS
from .settings import Setting, WritePolicy
from .values import (
    FixedPoint,
    Float32Percent,
    IntegerRange,
    NamedChoice,
    Switch,
    validate_choice,
)

SOURCES_WITHOUT_FIELDS = ('AFTERTOUCH', 'PITCHBEND', 'KEYTRACKING', 'VELOCITY', 'FILL')
MATRIX_SOURCES = ('CC', 'CV IN', 'LFO', *SOURCES_WITHOUT_FIELDS)


class ProjectLfo:
    __slots__ = ('_raw',)

    _location = ('project.dat lfo_a', 'project.dat lfo_b')

    waveform = Setting(must_be=NamedChoice('LFO_WAVEFORMS'))
    sync = Setting(must_be=Switch(), write_policy=WritePolicy.CHECK_ENCODING)
    rate = Setting(must_be=NamedChoice('LFO_RATES'), write_policy=WritePolicy.PRESERVE_VALUE)
    free_rate = Setting(must_be=IntegerRange(0, 255), write_policy=WritePolicy.CHECK_ENCODING)
    phase = Setting(must_be=IntegerRange(-32768, 32767), write_policy=WritePolicy.CHECK_ENCODING)
    level = Setting(must_be=IntegerRange(0, 255), write_policy=WritePolicy.CHECK_ENCODING)

    @property
    def raw(self):
        return self._raw

    def __init__(self, raw):
        self._raw = raw


class MatrixRow:
    __slots__ = ('_track', '_index')

    _location = 'project.dat tracks[].effects.slots{}.rows[]'

    consume = Setting(must_be=Switch(), write_policy=WritePolicy.CHECK_ENCODING)
    polarity = Setting(must_be=NamedChoice('POLARITIES', or_code_up_to=255), write_policy=WritePolicy.PRESERVE_VALUE)
    depth = Setting(must_be=Float32Percent(), label='Depth', write_policy=WritePolicy.CHECK_ENCODING)
    offset = Setting(
        must_be=FixedPoint(10, 0, 65535, 'tenths of a percent'), label='Offset', write_policy=WritePolicy.CHECK_ENCODING
    )
    _destination = Destination(
        key='destination', effects_on=EffectTrack.OWN, refused_types=INVALID_MATRIX_DESTINATIONS
    )

    @property
    def track(self):
        return self._track

    @property
    def index(self):
        return self._index

    def __init__(self, track, index):
        self._track = track
        self._index = index

    @property
    def raw(self):
        return self.track.raw['effects']['slots']['0']['rows'][self.index]

    @property
    def source(self):
        return deepcopy(self.raw['source'])

    @property
    def destination(self):
        return deepcopy(self.raw['destination'])

    def set_source(self, source_type: str | None, **fields) -> None:
        source: dict | None
        if source_type == 'LFO' and fields.keys() == {'lfo'}:
            source = dict(type='LFO', lfo=validate_choice('LFO', fields['lfo'], ('A', 'B')))
        elif source_type in ('CC', 'CV IN'):
            source = create_destination(source_type, fields, role='source')
        elif not fields and source_type in (None, *SOURCES_WITHOUT_FIELDS):
            source = None if source_type is None else dict(type=source_type)
        else:
            raise InvalidValueError(describe_source_fault(source_type, fields))
        self.raw['source'] = source

    def set_destination(self, destination_type: str | None, **fields) -> None:
        MatrixRow._destination.accept_type(destination_type)
        self.raw['destination'] = resolve_destination(
            self.track, destination_type, fields, refused_types=INVALID_MATRIX_DESTINATIONS
        )


def describe_source_fault(source_type, fields):
    if source_type is not None and source_type not in MATRIX_SOURCES:
        *others, last = MATRIX_SOURCES
        return f'Unknown MATRIX source {source_type!r}. Choose from {", ".join(others)} or {last}'
    expected = ('lfo',) if source_type == 'LFO' else ()
    return f'Invalid {source_type} source fields ({describe_field_problems(expected, fields)})'


def describe_effect_fault(track, effect, any_track):
    expected = 'this project' if any_track else f'track {track.number}'
    target = getattr(effect, 'track', None)
    if target is None or not hasattr(effect, 'type'):
        found = repr(effect)
    else:
        found = f'{effect.type} of track {target.number}'
        if target.project is not track.project:
            found += ' of another project'
    return f'Expected an effect of {expected}. Got {found}'


def resolve_destination(track, destination_type, fields, *, any_track=False, refused_types=()):
    if destination_type is None and not fields:
        return None
    if destination_type == 'FX':
        expected = ('effect', 'parameter')
        if fields.keys() != set(expected):
            raise InvalidValueError(f'Invalid FX destination fields ({describe_field_problems(expected, fields)})')
        effect = fields['effect']
        target = getattr(effect, 'track', None)
        if target is not track and (not any_track or getattr(target, 'project', None) is not track.project):
            raise InvalidValueError(describe_effect_fault(track, effect, any_track))
        if not any(item.raw is effect.raw for item in target.effects):
            raise InvalidValueError(f'The effect is no longer on track {target.number}')
        return effect._create_destination(fields['parameter'])
    accepted_types = [name for name in ('FX', *DESTINATION_PARTS) if name not in refused_types]
    if destination_type not in accepted_types:
        raise InvalidValueError(f'Unknown destination {destination_type!r}. Choose from {", ".join(accepted_types)}')
    return create_destination(destination_type, fields)
