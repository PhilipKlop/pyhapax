from __future__ import annotations

from collections.abc import Iterable, Iterator
from enum import Enum
from typing import Any

from ..definitions import FORMAT_DEFINITION, RELEASE, get_table
from ..definitions.catalog import get_name_for_code
from ..definitions.destinations import decode_destination_parts
from ..storage.project_data import get_records
from .effect_parameters import ANY_STORED_VALUE, EFFECT_PARAMETERS
from .errors import DomainError, InvalidValueError
from .locations import RecordContext, get_location
from .numbers import is_integer, validate_integer
from .settings import Declaration, Fault
from .values import IntegerRange, format_boolean_fault

DESTINATION_LABELS = tuple(label for label in get_table('DESTINATION_TYPES') if label != 'POLY AFTERTOUCH')
SEVEN_BITS, FOURTEEN_BITS, SIXTEEN_BITS = IntegerRange(0, 127), IntegerRange(0, 16383), IntegerRange(0, 65535)
DESTINATION_PARTS = {
    'CC': {'number': SEVEN_BITS},
    'NRPN': {'msb': SEVEN_BITS, 'lsb': SEVEN_BITS, 'bits': IntegerRange(7, 14)},
    'CC PAIR': {'first_number': SEVEN_BITS, 'second_number': SEVEN_BITS},
    'CV IN': {'number': IntegerRange(1, 2)},
    'CV OUT': {'number': IntegerRange(1, 4)},
    'VOID': {'number': IntegerRange(1, 254)},
    'PITCHBEND': {},
    'AFTERTOUCH': {},
    'PC': {},
    'VELOCITY': {},
}
HIGH_RESOLUTION_NRPN = 'NRPN 14-BIT'
DESTINATION_VALUES = {
    'CC': SEVEN_BITS,
    'NRPN': SEVEN_BITS,
    HIGH_RESOLUTION_NRPN: FOURTEEN_BITS,
    'CC PAIR': FOURTEEN_BITS,
    'CV IN': SIXTEEN_BITS,
    'CV OUT': SIXTEEN_BITS,
    'VOID': SEVEN_BITS,
    'PITCHBEND': FOURTEEN_BITS,
    'AFTERTOUCH': SEVEN_BITS,
    'POLY AFTERTOUCH': SEVEN_BITS,
    'PC': SEVEN_BITS,
    'VELOCITY': SIXTEEN_BITS,
}


def create_destination(destination_type, fields):
    if not isinstance(destination_type, str) or destination_type not in DESTINATION_PARTS:
        raise InvalidValueError(f'Unsupported automation destination {destination_type!r}')
    parts = DESTINATION_PARTS[destination_type]
    if parts.keys() != fields.keys():
        missing = sorted(parts.keys() - fields.keys())
        extra = sorted(fields.keys() - parts.keys())
        problems = []
        if missing:
            problems.append('missing ' + ', '.join(missing))
        if extra:
            problems.append('unexpected ' + ', '.join(extra))
        raise InvalidValueError(f'Invalid {destination_type} destination fields ({", ".join(problems)})')
    for key, must_be in parts.items():
        must_be.accept(key, fields[key])
    if destination_type == 'NRPN' and fields['bits'] not in (7, 14):
        raise InvalidValueError('NRPN values must use 7 or 14 bits')
    return dict(type=destination_type, **fields)


def get_effect_track(track, destination):
    index = validate_integer('Effect track', destination['track'], 0, len(track.project.tracks) - 1)
    return track.project.tracks[index]


def get_destination_value_rule(destination: dict[str, Any]) -> IntegerRange:
    target = destination['type']
    if target == 'NRPN' and destination.get('bits') == 14:
        target = HIGH_RESOLUTION_NRPN
    if target not in DESTINATION_VALUES:
        raise InvalidValueError(f'Unknown automation destination {target!r}')
    return DESTINATION_VALUES[target]


class EffectTrack(Enum):
    OWN = 'own'
    NAMED = 'named'
    OWN_AND_NAMED = 'own and named'


class Target:
    __slots__ = ('fields', 'effect', 'position', 'has_missing_parameter')

    def __init__(self, fields: dict[str, Any]) -> None:
        self.fields = fields
        self.effect: str | None = None
        self.position = 0
        self.has_missing_parameter = False


class Destination(Declaration):
    def __init__(
        self,
        *,
        effects_on: EffectTrack,
        refused_types: tuple[str, ...] = (),
        parameter_must_exist: bool = False,
        fills_record: bool = False,
        key: str | None = None,
    ) -> None:
        super().__init__(key)
        self.effects_on = effects_on
        self.refused_types = refused_types
        self.parameter_must_exist = parameter_must_exist
        self.fills_record = fills_record

    def accept_type(self, destination_type: Any) -> None:
        if destination_type in self.refused_types:
            raise InvalidValueError(f'Cannot use {destination_type} as a MATRIX destination')

    def find_target(self, record: dict[str, Any], context: RecordContext) -> Target:
        key = id(self), id(record)
        if key not in context.cache:
            target = Target(self._read_fields(record))
            if target.fields.get('type') == 'FX' and self.parameter_must_exist:
                self._find_parameter(target, context)
            context.cache[key] = target
        return context.cache[key]

    def _read_fields(self, record: dict[str, Any]) -> dict[str, Any]:
        destination = record if self.fills_record else record.get(self.key)
        if not isinstance(destination, dict):
            return {}
        target_type = get_name_for_code(destination.get('type'), get_table('DESTINATION_TYPES'))
        if not isinstance(target_type, str):
            return {}
        first, second = destination.get('byte_4'), destination.get('byte_5')
        if is_integer(first) and is_integer(second):
            return dict(type=target_type, **decode_destination_parts(FORMAT_DEFINITION, target_type, first, second))
        return dict(destination, type=target_type)

    def _find_parameter(self, target: Target, context: RecordContext) -> None:
        track = target.fields.get('track') if self.effects_on is EffectTrack.NAMED else context.track_index
        tracks = context.tracks
        if not is_integer(track) or not 0 <= track < len(tracks):
            return
        release = context.release
        for slot in iter_effect_slots(tracks[track]):
            if not is_integer(slot.get('effect_id')) or slot['effect_id'] != target.fields.get('effect_id'):
                continue
            effect = get_name_for_code(slot.get('type'), release.get('tables', {}).get('effect_names'))
            if not isinstance(effect, str):
                return
            known = len(release.get('effect_parameter_panel_ranges', {}).get(effect, []))
            for position, parameter in enumerate(get_records(slot, 'parameters')):
                if (
                    isinstance(parameter, dict)
                    and is_integer(parameter.get('index'))
                    and parameter['index'] == target.fields.get('parameter_index')
                    and position < known
                ):
                    target.effect, target.position = effect, position
                    return
            target.has_missing_parameter = True
            return

    def _find_effect_faults(self, fields: dict[str, Any], context: RecordContext) -> Iterator[Fault]:
        identifier, owner = fields.get('effect_id'), context.track_index
        if not is_integer(identifier) or not is_integer(owner):
            return
        named = fields.get('track')
        track = named if self.effects_on is EffectTrack.NAMED and is_integer(named) else owner
        if not has_effect(context, track, identifier):
            yield 'effect_id', f'refers to missing effect {identifier} on track {track}'
        elif self.effects_on is EffectTrack.OWN_AND_NAMED and is_integer(named) and owner != named:
            if not has_effect(context, named, identifier):
                yield 'track', f'track {named} has no effect {identifier}'
            elif context.report_warning:
                context.report_warning(f'{context.path} displays track {named} but changes track {owner}')

    def iter_faults(self, record: dict[str, Any], context: RecordContext) -> Iterator[Fault]:
        target = self.find_target(record, context)
        target_type = target.fields.get('type')
        prefix = '' if self.fills_record else f'{self.key}.'
        if target_type in self.refused_types:
            yield f'{prefix}type', f'cannot use {target_type} as a MATRIX destination'
        if target_type != 'FX':
            return
        boolean_fields = [
            field for field in ('effect_id', 'track', 'parameter_index') if isinstance(target.fields.get(field), bool)
        ]
        for field in boolean_fields:
            yield prefix + field, format_boolean_fault(target.fields[field])
        if boolean_fields:
            return
        if context.tracks:
            for key, message in self._find_effect_faults(target.fields, context):
                yield prefix + key, message
        elif context.report_warning:
            context.report_warning(f'{context.path} needs project.dat to check the effect and parameter')
        if target.has_missing_parameter:
            yield f'{prefix}parameter_index', 'missing effect parameter'


def iter_effect_slots(track: Any) -> Iterable[dict[str, Any]]:
    effects = track.get('effects') if isinstance(track, dict) else None
    slots = effects.get('slots') if isinstance(effects, dict) else None
    return [slot for slot in slots.values() if isinstance(slot, dict)] if isinstance(slots, dict) else []


def has_effect(context: RecordContext, track: int, identifier: int) -> bool:
    key = 'effect identifiers', track
    if key not in context.cache:
        tracks = context.tracks
        slots = iter_effect_slots(tracks[track]) if 0 <= track < len(tracks) else ()
        context.cache[key] = {slot['effect_id'] for slot in slots if is_integer(slot.get('effect_id'))}
    return identifier in context.cache[key]


class DestinationValueRole(Enum):
    INSTRUMENT_DEFAULT = 'instrument default'
    LANE_DEFAULT = 'lane default'
    ROW = 'row'
    POINT = 'point'


CHOICES_ON_THE_AUTOMATION_PAGE_ONLY = {
    'ECHO': ('VEL CURV', 'GATE CURV'),
    'OUTPUT': ('OUTPUT',),
    'SCALER': ('STICK',),
    'SHAPER': ('CURVE',),
}
AUTOMATION_DISPLAY_MAXIMA = {('LFO', 'WAVEFOR'): 5, ('OUTPUT', 'CHANNEL'): 16}


class DestinationValue(Declaration):
    def __init__(
        self,
        *,
        destination: Destination,
        role: DestinationValueRole,
        in_list: bool = False,
        key: str | None = None,
    ) -> None:
        super().__init__(key)
        self.destination = destination
        self.role = role
        self.in_list = in_list

    def accept(self, track: Any, destination: dict[str, Any], value: Any) -> int:
        if destination['type'] != 'FX':
            return get_destination_value_rule(destination).accept('Automation value', value)
        for effect in get_effect_track(track, destination).effects:
            if effect.raw['effect_id'] == destination['effect_id']:
                for position, parameter in enumerate(effect.raw['parameters']):
                    if parameter['index'] == destination['parameter_index']:
                        if isinstance(value, str):
                            value = effect._resolve_value(position, value)
                        return self._accept_effect_value(RELEASE, effect.type, position, value)
        raise DomainError('The target effect parameter is missing')

    def _get_point_maximum(self, release: dict[str, Any], effect: str, position: int) -> int:
        name = release['effect_parameter_defaults'][effect][position][0]
        choices = (*EFFECT_PARAMETERS.choices.get(effect, ()), *CHOICES_ON_THE_AUTOMATION_PAGE_ONLY.get(effect, ()))
        if name not in choices:
            return ANY_STORED_VALUE[1]
        panel_maximum = release['effect_parameter_panel_ranges'][effect][position]['to']
        return AUTOMATION_DISPLAY_MAXIMA.get((effect, name), panel_maximum)

    def _accept_effect_value(
        self, release: dict[str, Any], effect: str, position: int, value: Any, report_warning: Any = None
    ) -> int:
        limits = release['effect_parameter_panel_ranges'][effect][position]
        name = release['effect_parameter_defaults'][effect][position][0]
        if self.role is DestinationValueRole.INSTRUMENT_DEFAULT:
            return validate_integer(name, value, *EFFECT_PARAMETERS.get_limits(effect, position, release))
        SIXTEEN_BITS.accept(name, value)
        played = min(max(value, limits['from']), limits['to'])
        if value == played:
            return value
        message = f'{effect} {name} {value} plays as {played}.'
        if self.role is DestinationValueRole.POINT and value > self._get_point_maximum(release, effect, position):
            raise InvalidValueError(
                f"{message} Store {played} because pressing the point's pad can stop the Hapax."
            )
        if report_warning:
            report_warning(message)
        return value

    def _find_target(self, record: dict[str, Any], context: RecordContext) -> tuple[Target, str]:
        location = get_location(self.destination.owner)
        holder, path = context.enclosing.get(location, (record, context.path))
        return self.destination.find_target(holder, context), path

    def iter_faults(self, record: dict[str, Any], context: RecordContext) -> Iterator[Fault]:
        target, _ = self._find_target(record, context)
        if 'type' not in target.fields or target.has_missing_parameter:
            return
        stored = record.get(self.key)
        values = (
            [(f'{self.key}.{index}', value) for index, value in enumerate(get_records(record, self.key))]
            if self.in_list
            else [(self.key, stored)]
        )
        for path, value in values:
            if isinstance(value, bool):
                yield path, format_boolean_fault(value)
            if not is_integer(value):
                continue
            try:
                self._check_stored_value(target, value, f'{context.path}.{path}', context)
            except InvalidValueError as error:
                yield path, str(error)

    def _check_stored_value(self, target: Target, value: int, path: str, context: RecordContext) -> None:
        if target.fields['type'] != 'FX':
            get_destination_value_rule(target.fields).accept('Automation value', value)
        elif target.effect is not None:
            report = context.report_warning
            self._accept_effect_value(
                context.release,
                target.effect,
                target.position,
                value,
                None if report is None else lambda message: report(f'{path} {message}'),
            )


    def get_stored_limits(self, effect: str, position: int) -> tuple[int, int]:
        if self.role is DestinationValueRole.INSTRUMENT_DEFAULT:
            return EFFECT_PARAMETERS.get_limits(effect, position)
        if self.role is DestinationValueRole.POINT:
            return 0, self._get_point_maximum(RELEASE, effect, position)
        return ANY_STORED_VALUE


class RepeatedDestinationWarning(Declaration):
    def __init__(self, *, destination: Destination, consequence: str) -> None:
        super().__init__()
        self.destination = destination
        self.consequence = consequence

    def iter_list_faults(self, records: list[Any], context: RecordContext) -> Iterable[Fault]:
        if context.report_warning is None:
            return ()
        first_path_by_destination: dict[frozenset[tuple[str, Any]], str] = {}
        for index, record in enumerate(records):
            fields = self.destination.find_target(record, context).fields if isinstance(record, dict) else {}
            identity = identify_destination(fields)
            if identity is None:
                continue
            path = f'{context.path}.{index}'
            if identity in first_path_by_destination:
                context.report_warning(
                    f'{path}.{self.destination.key} repeats '
                    f'{first_path_by_destination[identity]}.{self.destination.key}. {self.consequence}'
                )
            else:
                first_path_by_destination[identity] = path
        return ()


def identify_destination(fields: dict[str, Any]) -> frozenset[tuple[str, Any]] | None:
    identity = {key: value for key, value in fields.items() if key != 'bytes_6_7'}
    if identity.get('type') == 'FX':
        identity.pop('project', None)
    for key in ('byte_4', 'byte_5'):
        if identity.get(key) == 0:
            del identity[key]
    if not identity or any(not isinstance(value, (str, int)) for value in identity.values()):
        return None
    return frozenset(identity.items())
