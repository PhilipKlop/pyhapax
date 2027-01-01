from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any

from ..definitions import RELEASE
from ..definitions.catalog import get_name_for_code
from .locations import RecordContext
from .messages import format_message
from .numbers import is_integer
from .settings import Declaration, Fault

ANY_STORED_VALUE = (0, 65535)


class EffectParameters(Declaration):
    def __init__(
        self,
        *,
        choices: dict[str, tuple[str, ...]],
        stored_limits: dict[tuple[str, str], tuple[int, int]],
        other_orders: dict[str, tuple[int, ...]],
        key: str | None = None,
    ) -> None:
        super().__init__(key)
        self.choices = choices
        self.stored_limits = stored_limits
        self.other_orders = other_orders

    def get_limits(self, effect: str, position: int, release: dict[str, Any] = RELEASE) -> tuple[int, int]:
        name = release['effect_parameter_defaults'][effect][position][0]
        if (effect, name) in self.stored_limits:
            return self.stored_limits[effect, name]
        if name not in self.choices.get(effect, ()):
            return ANY_STORED_VALUE
        limits = release['effect_parameter_panel_ranges'][effect][position]
        return limits['from'], limits['to']

    def iter_faults(self, record: dict[str, Any], context: RecordContext) -> Iterator[Fault]:
        release = context.release
        effect = get_name_for_code(record.get('type'), release.get('tables', {}).get('effect_names'))
        parameters = record.get(self.key)
        if not isinstance(effect, str) or not isinstance(parameters, list):
            return
        defaults = release.get('effect_parameter_defaults', {}).get(effect)
        if not defaults:
            return
        if len(parameters) != len(defaults):
            yield self.key, format_message(
                'wrong_parameter_count', label=effect, expected=len(defaults), count=len(parameters)
            )
            return
        if not all(isinstance(parameter, dict) for parameter in parameters):
            return
        order = tuple(parameter.get('index') for parameter in parameters)
        if order == self.other_orders.get(effect) and not any(isinstance(index, bool) for index in order):
            return
        ranges = release.get('effect_parameter_panel_ranges', {}).get(effect, [])
        for position, (name, index, _) in enumerate(defaults):
            path, label = f'{self.key}.{position}', f'{effect} {name}'
            if order[position] != index or isinstance(order[position], bool):
                yield f'{path}.index', format_message(
                    'wrong_parameter_index', expected=index, parameter=label, value=repr(order[position])
                )
                continue
            if position >= len(ranges):
                continue
            minimum, maximum = self.get_limits(effect, position, release)
            for location, value in iter_parameter_values(parameters[position], path):
                if isinstance(value, bool):
                    yield location, format_message('boolean_for_parameter', parameter=label, value=value)
                elif is_integer(value) and not minimum <= value <= maximum:
                    yield location, format_message(
                        'outside_parameter_range', minimum=minimum, maximum=maximum, parameter=label, value=value
                    )


def iter_parameter_values(parameter: dict[str, Any], path: str) -> Iterable[tuple[str, Any]]:
    yield f'{path}.value', parameter.get('value')
    locks = parameter.get('pattern_locks')
    if isinstance(locks, dict):
        for pattern, value in locks.items():
            yield f'{path}.pattern_locks.{pattern}', value


EFFECT_PARAMETERS = EffectParameters(
    key='parameters',
    choices={
        'ARP': ('STYLE', 'RATE', 'RE-TRIG'),
        'CHANCE': ('LOT', 'SYNC'),
        'ECHO': ('RATE',),
        'ENV': ('SIDECHAIN',),
        'EUCLID': ('RATE',),
        'LFO': ('RATE', 'WAVEFOR'),
        'OUTPUT': ('CHANNEL',),
        'REGISTER': ('RATE',),
        'SCALER': ('SCALE', 'KEY'),
        'SWING': ('SYNC',),
    },
    stored_limits={('LFO', 'WAVEFOR'): (0, 5)},
    other_orders={'SHAPER': (0, 1, 2, 3, 4, 5, 6, 255)},
)
