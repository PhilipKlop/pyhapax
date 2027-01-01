from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from enum import Enum
from typing import Any, Generic, TypeVar, overload

from ..definitions import get_table
from ..definitions.catalog import find_code_for_name, read_stored_number
from .errors import CapacityError, InvalidValueError
from .locations import RecordContext, get_location
from .messages import format_message
from .numbers import is_integer, validate_integer
from .pitch import MidiPitch
from .timing import TICKS_PER_SIXTEENTH_NOTE
from .values import Index, ValueRule, find_boolean_fault, format_boolean_fault

Value = TypeVar('Value')
Fault = tuple[str, str]


class WritePolicy(Enum):
    VALIDATE = 'validate'
    CHECK_ENCODING = 'check_encoding'
    PRESERVE_VALUE = 'preserve_value'


class Declaration:
    write_policy = WritePolicy.VALIDATE
    key: str
    name: str
    owner: type

    def __init__(self, key: str | None = None) -> None:
        if key is not None:
            self.key = key

    def __set_name__(self, owner: type, name: str) -> None:
        self.owner = owner
        self.name = name
        if not hasattr(self, 'key'):
            self.key = name

    def iter_faults(self, record: dict[str, Any], context: RecordContext) -> Iterable[Fault]:
        return ()

    def iter_list_faults(self, records: list[Any], context: RecordContext) -> Iterable[Fault]:
        return ()


class StoredValue(Declaration, Generic[Value]):
    @overload
    def __get__(self, instance: None, owner: type) -> StoredValue[Value]: ...

    @overload
    def __get__(self, instance: Any, owner: type) -> Value: ...

    def __get__(self, instance: Any, owner: type) -> Any:
        return self if instance is None else instance.raw[self.key]

    def __set__(self, instance: Any, value: Any) -> None:
        raise AttributeError(f'{self.name} is read-only')


class Setting(Declaration, Generic[Value]):
    def __init__(
        self,
        *,
        must_be: ValueRule[Value],
        key: str | None = None,
        group: str | None = None,
        label: str | None = None,
        write_policy: WritePolicy = WritePolicy.VALIDATE,
        read_as: Callable[[Any], Value] | None = None,
    ) -> None:
        super().__init__(key)
        self.must_be = must_be
        self.group = group
        self.label = label
        self.write_policy = write_policy
        self.read_as = read_as
        self.dependents: list[SumConstraint] = []

    def __set_name__(self, owner: type, name: str) -> None:
        super().__set_name__(owner, name)
        if self.label is None:
            self.label = self.key

    def _get_settings(self, instance: Any) -> dict[str, Any]:
        settings = instance.raw if self.group is None else instance.raw[self.group]
        if self.key not in settings:
            raise InvalidValueError(f'{self.key} is unavailable on {type(instance).__name__}')
        return settings

    @overload
    def __get__(self, instance: None, owner: type) -> Setting[Value]: ...

    @overload
    def __get__(self, instance: Any, owner: type) -> Value: ...

    def __get__(self, instance: Any, owner: type) -> Any:
        if instance is None:
            return self
        value = self._get_settings(instance)[self.key]
        return value if self.read_as is None else self.read_as(value)

    def __set__(self, instance: Any, value: Any) -> None:
        settings = self._get_settings(instance)
        accepted = self.accept(value)
        for dependent in self.dependents:
            dependent.check_change(instance, self, accepted)
        settings[self.key] = accepted

    def accept(self, value: Any) -> Value:
        return self.must_be.accept(self.label or self.key, value)

    def iter_faults(self, record: dict[str, Any], context: RecordContext) -> Iterable[Fault]:
        path = self.key
        if self.group is not None:
            group = record.get(self.group)
            if not isinstance(group, dict):
                return ()
            record, path = group, f'{self.group}.{self.key}'
        if self.key not in record:
            return ()
        message = self.must_be.find_fault(self.label or self.key, record[self.key])
        return () if message is None else ((path, message),)


class ListElements(Declaration, Generic[Value]):
    def __init__(self, *, each_must_be: ValueRule[Value], key: str | None = None, label: str | None = None) -> None:
        super().__init__(key)
        self.each_must_be = each_must_be
        self.label = label

    def accept(self, values: Iterable[Any]) -> list[Value]:
        return [self.each_must_be.accept(self.label or self.key, value) for value in values]

    def iter_faults(self, record: dict[str, Any], context: RecordContext) -> Iterator[Fault]:
        values = record.get(self.key)
        if not isinstance(values, list):
            return
        for index, value in enumerate(values):
            message = self.each_must_be.find_fault(self.label or self.key, value)
            if message is not None:
                yield f'{self.key}.{index}', message


class MaximumItemCount(Declaration):
    def __init__(self, *, max_items: int, item_name: str, key: str | None = None, write_policy: WritePolicy = WritePolicy.VALIDATE) -> None:
        super().__init__(key)
        self.max_items = max_items
        self.item_name = item_name
        self.write_policy = write_policy

    def allows_count(self, count: int) -> bool:
        return count <= self.max_items

    def check_count(self, count: int) -> None:
        if not self.allows_count(count):
            raise CapacityError(f'{count} {self.item_name} exceed the maximum of {self.max_items}')

    def iter_faults(self, record: dict[str, Any], context: RecordContext) -> Iterable[Fault]:
        items = record.get(self.key)
        if not isinstance(items, list) or self.allows_count(len(items)):
            return ()
        message = format_message('too_many_items', maximum=self.max_items, count=len(items))
        return ((self.key, message),)


class RecordIndex(Declaration):
    def iter_faults(self, record: dict[str, Any], context: RecordContext) -> Iterable[Fault]:
        if self.key not in record:
            return ()
        number = record[self.key]
        if number == context.index and not isinstance(number, bool):
            return ()
        return ((self.key, format_message('wrong_index', expected=context.index, value=record[self.key])),)


class UniqueIndex(Declaration):
    def __init__(self, *, count: int, key: str | None = None) -> None:
        super().__init__(key)
        self.count = count

    def iter_list_faults(self, records: list[Any], context: RecordContext) -> Iterator[Fault]:
        used_indices = set()
        for index, record in enumerate(records):
            number = record.get(self.key) if isinstance(record, dict) else None
            if isinstance(number, bool):
                yield f'{index}.{self.key}', format_boolean_fault(number)
            if not is_integer(number):
                continue
            message = Index(self.count).find_fault(self.key, number)
            if message is not None:
                yield f'{index}.{self.key}', message
            if number in used_indices:
                yield str(index), format_message('repeated_index', key=self.key, number=number + 1)
            used_indices.add(number)


class RepeatWarning(Declaration):
    def __init__(self, *, value_name: str, key: str | None = None) -> None:
        super().__init__(key)
        self.value_name = value_name

    def iter_list_faults(self, records: list[Any], context: RecordContext) -> Iterable[Fault]:
        if context.report_warning is None:
            return ()
        first: dict[int, int] = {}
        for index, record in enumerate(records):
            value = record.get(self.key) if isinstance(record, dict) else None
            if not is_integer(value):
                continue
            if value in first:
                context.report_warning(
                    f'{context.path}.{index}.{self.key} repeats {self.value_name} {value} from index {first[value]}'
                )
            else:
                first[value] = index
        return ()


class Reference(Declaration):
    def __init__(self, target_type: Any, *, lookup: Index | StoredValue[int], key: str | None = None) -> None:
        super().__init__(key)
        self.target_type = target_type
        self.lookup = lookup
        self.dependents: list[SumConstraint] = []

    def __get__(self, instance: Any, owner: type) -> Any:
        return self if instance is None else self.target_type._follow_reference(instance, instance.raw[self.key])

    def __set__(self, instance: Any, value: Any) -> None:
        index = self.target_type._resolve_reference(instance, value)
        for dependent in self.dependents:
            dependent.check_change(instance, self, self.target_type._follow_reference(instance, index))
        instance.raw[self.key] = index

    def get_referenced_setting(self, setting: Setting[int]) -> ReferencedSetting:
        return ReferencedSetting(self, setting)

    def find_record(self, record: dict[str, Any], context: RecordContext) -> dict[str, Any] | None:
        value = record.get(self.key)
        if not is_integer(value):
            return None
        targets = context.find_records(get_location(self.target_type))
        if isinstance(self.lookup, StoredValue):
            key = self.lookup.key
            return next((item for item in targets if isinstance(item, dict) and item.get(key) == value), None)
        target = targets[value] if 0 <= value < min(self.lookup.count, len(targets)) else None
        return target if isinstance(target, dict) else None

    def iter_faults(self, record: dict[str, Any], context: RecordContext) -> Iterable[Fault]:
        value = record.get(self.key)
        if not is_integer(value):
            message = find_boolean_fault(value)
            return () if message is None else ((self.key, message),)
        if isinstance(self.lookup, StoredValue):
            if value in context.collect_numbers(get_location(self.target_type), self.lookup.key):
                return ()
            return ((self.key, format_message('missing_record', key=self.key, value=value)),)
        message = self.lookup.find_fault(self.key, value)
        return () if message is None else ((self.key, message),)


class ReferencedSetting:
    def __init__(self, reference: Reference, setting: Setting[int]) -> None:
        self.reference = reference
        self.setting = setting


class SumConstraint(Declaration):
    def __init__(self, *terms: ReferencedSetting | Setting[int], must_be: type[MidiPitch]) -> None:
        super().__init__()
        self.terms = terms
        self.must_be = must_be
        for term in terms:
            for dependency in (term.reference, term.setting) if isinstance(term, ReferencedSetting) else (term,):
                dependency.dependents.append(self)

    def __get__(self, instance: Any, owner: type) -> Any:
        return self if instance is None else self._add_terms(instance)

    def __set__(self, instance: Any, value: Any) -> None:
        keys = [term.reference.key if isinstance(term, ReferencedSetting) else term.key for term in self.terms]
        raise AttributeError(f'{self.name} is read-only. Set {" or ".join(keys)}')

    def check(self, *values: int) -> int:
        total = sum(values)
        self.must_be(total)
        return total

    def _add_terms(self, instance: Any, changed_setting: Any = None, value: Any = None) -> int:
        values = []
        for term in self.terms:
            if isinstance(term, ReferencedSetting):
                if changed_setting is term.setting:
                    values.append(value)
                    continue
                target = value if changed_setting is term.reference else term.reference.__get__(instance, type(instance))
                values.append(term.setting.__get__(target, type(target)))
            else:
                values.append(value if changed_setting is term else term.__get__(instance, type(instance)))
        return self.check(*values)

    def check_change(self, instance: Any, changed_setting: Any, value: Any) -> None:
        referenced_setting = next(
            (term for term in self.terms if isinstance(term, ReferencedSetting) and changed_setting is term.setting), None
        )
        records = (
            (instance,) if referenced_setting is None
            else referenced_setting.reference.target_type._iter_referrers(instance)
        )
        for record in records:
            self._add_terms(record, changed_setting, value)

    def iter_faults(self, record: dict[str, Any], context: RecordContext) -> Iterable[Fault]:
        total, referenced, error_field = 0, {}, self.key
        for term in self.terms:
            if isinstance(term, ReferencedSetting):
                target = term.reference.find_record(record, context)
                value = None if target is None else target.get(term.setting.key)
                index = record.get(term.reference.key)
            else:
                value, error_field = record.get(term.key), term.key
            if not is_integer(value):
                return ()
            if isinstance(term, ReferencedSetting) and is_integer(index):
                referenced = dict(reference=term.reference.key, number=index + 1, setting=term.setting.key, value=value)
            total += value
        minimum, maximum = self.must_be.limits
        if minimum <= total <= maximum:
            return ()
        message = format_message(
            'outside_sum_range', sum=self.name, total=total, minimum=minimum, maximum=maximum, **referenced
        )
        return ((error_field, message),)


START_LABEL, END_LABEL = 'Loop start', 'Loop end'


class LoopBoundaryError(InvalidValueError):
    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


class LoopWindow(Declaration):
    def __init__(
        self, *, start: StoredValue[int], end: StoredValue[int | None], within: Setting[int], step_in_ticks: int
    ) -> None:
        super().__init__()
        self.start = start
        self.end = end
        self.within = within
        self.step_in_ticks = step_in_ticks
        self.no_end = find_code_for_name(None, get_table('NO_LOOP_END'))

    def check(self, start: Any, end: Any, length_in_sixteenth_notes: int) -> int | None:
        duration = length_in_sixteenth_notes * TICKS_PER_SIXTEENTH_NOTE
        if is_integer(end) and end == self.no_end:
            end = None
        stored_end = duration if end is None else end
        for field, label, value, minimum, maximum in (
            (self.start.key, START_LABEL, start, 0, duration - 1),
            (self.end.key, END_LABEL, stored_end, 1, self.no_end - 1),
        ):
            try:
                validate_integer(label, value, minimum, maximum, unit='ticks')
            except InvalidValueError as error:
                raise LoopBoundaryError(field, str(error)) from error
            if min(value, duration) % self.step_in_ticks:
                raise LoopBoundaryError(
                    field, format_message('between_sixteenth_notes', label=label, value=value, step=self.step_in_ticks)
                )
        if stored_end <= start:
            raise LoopBoundaryError(
                self.end.key, format_message('end_before_start', label=END_LABEL, value=stored_end, start=start)
            )
        return end

    def iter_faults(self, record: dict[str, Any], context: RecordContext) -> Iterable[Fault]:
        start = read_stored_number(record.get(self.start.key))
        end = read_stored_number(record.get(self.end.key))
        length = record.get(self.within.key)
        for key, value in ((self.start.key, start), (self.end.key, end)):
            message = find_boolean_fault(value)
            if message is not None:
                return ((key, message),)
        if not is_integer(start) or not (end is None or is_integer(end)) or not is_integer(length) or length <= 0:
            return ()
        try:
            self.check(start, end, length)
        except LoopBoundaryError as error:
            return ((error.field, str(error)),)
        return ()
