from copy import deepcopy

from .destinations import Destination, EffectTrack, create_destination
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
            source = create_destination(source_type, fields)
        elif not fields and source_type in (
            None,
            'AFTERTOUCH',
            'PITCHBEND',
            'KEYTRACKING',
            'VELOCITY',
            'FILL',
        ):
            source = None if source_type is None else dict(type=source_type)
        else:
            raise InvalidValueError(f'Unsupported MATRIX source or fields for {source_type!r}')
        self.raw['source'] = source

    def set_destination(self, destination_type: str | None, **fields) -> None:
        MatrixRow._destination.accept_type(destination_type)
        self.raw['destination'] = resolve_destination(self.track, destination_type, fields)


def resolve_destination(track, destination_type, fields, *, automation=False):
    if destination_type is None and not fields:
        return None
    if destination_type == 'FX':
        if fields.keys() != {'effect', 'parameter'}:
            raise InvalidValueError('An FX destination needs an effect and a parameter')
        effect = fields['effect']
        target = getattr(effect, 'track', None)
        if target is not track and (not automation or getattr(target, 'project', None) is not track.project):
            scope = 'project' if automation else 'track'
            raise InvalidValueError(f'Choose an effect from this {scope} as the FX destination')
        if not any(item.raw is effect.raw for item in target.effects):
            raise InvalidValueError('The selected effect is missing. Choose an effect on the track')
        return effect._create_destination(fields['parameter'])
    return create_destination(destination_type, fields)
