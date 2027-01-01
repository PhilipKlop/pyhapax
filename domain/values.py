from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from typing import Any, Generic, Protocol, TypeVar

from ..definitions import get_table
from ..definitions.catalog import (
    get_stored_code,
    has_code_name,
    list_names,
    read_stored_number,
)
from .errors import InvalidValueError
from .messages import format_message
from .names import describe_choices
from .numbers import is_integer, is_number, validate_integer
from .timing import convert_units

Value = TypeVar('Value')
ValueType = TypeVar('ValueType', covariant=True)


class ValueRule(Protocol[ValueType]):
    def accept(self, label: str, value: Any) -> ValueType: ...

    def find_fault(self, label: str, value: Any) -> str | None: ...


def format_range_fault(minimum: int, maximum: int, value: Any) -> str:
    return format_message('outside_range', minimum=minimum, maximum=maximum, value=value)


def format_boolean_fault(value: bool) -> str:
    return format_message('boolean_for_number', value=value)


def find_boolean_fault(value: Any) -> str | None:
    return format_boolean_fault(value) if isinstance(value, bool) else None


def find_acceptance_fault(rule: ValueRule[Any], label: str, value: Any) -> str | None:
    try:
        rule.accept(label, value)
    except InvalidValueError as error:
        return str(error)
    return None


def validate_boolean(value: Any, label: str) -> bool:
    if not isinstance(value, bool):
        raise InvalidValueError(f'{label} must be True or False. Got {value!r}')
    return value


def validate_choice(label: str, value: Value, choices: Collection[Any]) -> Value:
    if isinstance(value, bool) or value not in choices:
        raise InvalidValueError(f'{label} does not accept {value!r}. {describe_choices(value, choices)}')
    return value


@dataclass(frozen=True)
class IntegerRange:
    minimum: int | None = None
    maximum: int | None = None

    def accept(self, label: str, value: Any) -> int:
        if self.minimum is None or self.maximum is None:
            if not is_integer(value):
                raise InvalidValueError(f'{label} must be an integer. Got {value!r}')
            return value
        return validate_integer(label, value, self.minimum, self.maximum)

    def find_fault(self, label: str, value: Any) -> str | None:
        if self.minimum is None or self.maximum is None:
            return find_boolean_fault(value)
        number = value if type(value) is int else read_stored_number(value)
        if not is_integer(number):
            return find_boolean_fault(number)
        try:
            self.accept(label, number)
        except InvalidValueError:
            return format_range_fault(self.minimum, self.maximum, number)
        return None


@dataclass(frozen=True)
class CurveValue(IntegerRange):
    def find_fault(self, label: str, value: Any) -> str | None:
        return find_acceptance_fault(self, label, value)


@dataclass(frozen=True)
class IntegerRangeWithExclusions:
    minimum: int
    maximum: int
    unsafe: tuple[int, ...]
    reason: str

    def accept(self, label: str, value: Any) -> int:
        validate_integer(label, value, self.minimum, self.maximum)
        if value in self.unsafe:
            raise InvalidValueError(format_message('unsafe_value', reason=self.reason.format(value=value)))
        return value

    def find_fault(self, label: str, value: Any) -> str | None:
        return find_acceptance_fault(self, label, value)


@dataclass(frozen=True)
class Index:
    count: int

    def accept(self, label: str, value: Any) -> int:
        return validate_integer(label, value, 0, self.count - 1)

    def find_fault(self, label: str, value: Any) -> str | None:
        try:
            self.accept(label, value)
        except InvalidValueError:
            return format_range_fault(0, self.count - 1, repr(value))
        return None


@dataclass(frozen=True)
class FixedPoint:
    parts_per_unit: int
    minimum: int
    maximum: int
    parts_name: str

    def accept(self, label: str, value: Any) -> float:
        try:
            parts = convert_units(value, self.parts_per_unit, self.parts_name)
            return validate_integer(label, parts, self.minimum, self.maximum) / self.parts_per_unit
        except InvalidValueError:
            minimum, maximum, increment = (
                f'{parts / self.parts_per_unit:g}' for parts in (self.minimum, self.maximum, 1)
            )
            raise InvalidValueError(
                format_message(
                    'outside_percent_range',
                    label=label, minimum=minimum, maximum=maximum, increment=increment, value=repr(value),
                )
            ) from None

    def find_fault(self, label: str, value: Any) -> str | None:
        return find_acceptance_fault(self, label, value) if is_number(value) else find_boolean_fault(value)


@dataclass(frozen=True)
class NamedChoice:
    table: str
    or_code_up_to: int | None = None

    @property
    def choices(self) -> tuple[Any, ...]:
        return tuple(list_names(get_table(self.table)))

    def accept(self, label: str, value: Any) -> Any:
        if self.or_code_up_to is not None and is_integer(value):
            return validate_integer(label, value, 0, self.or_code_up_to)
        return validate_choice(label, value, self.choices)

    def has_named_value(self, value: Any) -> bool:
        names = get_table(self.table)
        return has_code_name(get_stored_code(value, names), names)

    def find_fault(self, label: str, value: Any) -> str | None:
        if value is None or isinstance(value, str) or self.has_named_value(value):
            return None
        return format_message(
            'unknown_code', value=repr(read_stored_number(value)), choices=describe_choices(value, self.choices)
        )


@dataclass(frozen=True)
class RequiredNamedChoice(NamedChoice):
    def find_fault(self, label: str, value: Any) -> str | None:
        if self.has_named_value(value):
            return None
        return format_message(
            'outside_choices', choices=', '.join(self.choices), value=repr(read_stored_number(value))
        )


@dataclass(frozen=True)
class IntegerOrNamedChoice:
    count: int
    table: str

    @property
    def choices(self) -> tuple[int, ...]:
        return (*range(self.count), *list_names(get_table(self.table)))

    def accept(self, label: str, value: Any) -> int:
        if not is_integer(value):
            raise InvalidValueError(f'{label} must be an integer. Got {value!r}. {describe_choices(value, self.choices)}')
        return validate_choice(label, value, self.choices)

    def find_fault(self, label: str, value: Any) -> str | None:
        names = get_table(self.table)
        code = get_stored_code(value, names)
        if is_integer(code) and 0 <= code < len(self.choices):
            return None
        larger = ' or '.join(map(str, list_names(names)))
        return format_message(
            'outside_range_and_choices', maximum=self.count - 1, choices=larger, value=repr(read_stored_number(value))
        )


@dataclass(frozen=True)
class OrNone(Generic[Value]):
    rule: ValueRule[Value]

    def accept(self, label: str, value: Any) -> Value | None:
        return None if value is None else self.rule.accept(label, value)

    def find_fault(self, label: str, value: Any) -> str | None:
        return None if value is None else self.rule.find_fault(label, value)


@dataclass(frozen=True)
class OrText(Generic[Value]):
    text: str
    rule: ValueRule[Value]

    def accept(self, label: str, value: Any) -> Value | str:
        return value if value == self.text else self.rule.accept(label, value)

    def find_fault(self, label: str, value: Any) -> str | None:
        return None if value == self.text else self.rule.find_fault(label, value)


@dataclass(frozen=True)
class Boolean:
    def accept(self, label: str, value: Any) -> bool:
        return validate_boolean(value, label)

    def find_fault(self, label: str, value: Any) -> str | None:
        return None


@dataclass(frozen=True)
class Switch:
    maximum: int = 255

    def accept(self, label: str, value: Any) -> bool | int:
        if isinstance(value, bool):
            return value
        try:
            return validate_integer(label, value, 0, self.maximum)
        except InvalidValueError:
            raise InvalidValueError(
                f'{label} must be True, False or an integer from 0 to {self.maximum}. Got {value!r}'
            ) from None

    def find_fault(self, label: str, value: Any) -> str | None:
        if is_integer(value) and value > self.maximum:
            return format_message('unsafe_switch', value=value)
        return None


@dataclass(frozen=True)
class Latin1Text:
    def accept(self, label: str, value: Any) -> str:
        if not isinstance(value, str):
            raise InvalidValueError(f'{label} must be text. Got {value!r}')
        for index, character in enumerate(value):
            if character == '\x00':
                raise InvalidValueError(f'{label} contains a zero byte at index {index}')
            if ord(character) > 255:
                raise InvalidValueError(f'{label} contains {character!r} at index {index}. Use a Latin-1 character')
        return value

    def find_fault(self, label: str, value: Any) -> str | None:
        return None


@dataclass(frozen=True)
class Float32Percent:
    def accept(self, label: str, value: Any) -> float:
        largest = float.fromhex('0x1.fffffep+127') * 100
        if not is_number(value) or not -largest <= value <= largest:
            raise InvalidValueError(f'{label} must be a finite number. Got {value!r}')
        return float(value)

    def find_fault(self, label: str, value: Any) -> str | None:
        return None


@dataclass(frozen=True)
class Tempo:
    minimum: float
    maximum: float

    def accept(self, label: str, value: Any) -> float:
        if not is_number(value) or not self.minimum <= value <= self.maximum or round(value, 1) != value:
            raise InvalidValueError(
                f'Tempo must be {self.minimum} to {self.maximum} BPM in increments of 0.1. Got {value!r}'
            )
        return float(value)

    def find_fault(self, label: str, value: Any) -> str | None:
        return None
