from __future__ import annotations

from collections.abc import Callable
from typing import Any, NamedTuple

from ..definitions.catalog import is_integer
from ..storage.project_data import PROJECT_FILE, get_records

LIST, DICTIONARY = '[]', '{}'
UNRESOLVED_TRACK_INDEX = object()


def get_location(record_class: Any) -> str:
    return record_class._location


def split_location(location: str) -> tuple[str, tuple[tuple[str, str], ...]]:
    file_name, _, path = location.partition(' ')
    parts = []
    for part in path.split('.') if path else ():
        brackets = part[-2:] if part.endswith((LIST, DICTIONARY)) else ''
        parts.append((part.removesuffix(brackets), brackets))
    return file_name, tuple(parts)


class Correction(NamedTuple):
    path: str
    value: int


class RecordContext:
    __slots__ = (
        'files', 'release', 'report_warning', 'corrections', 'track_index', 'index', 'path', 'enclosing', 'cache'
    )

    def __init__(
        self,
        files: dict[str, Any],
        release: dict[str, Any],
        report_warning: Callable[[str], None] | None = None,
        corrections: list[Correction] | None = None,
    ) -> None:
        self.files = files
        self.release = release
        self.report_warning = report_warning
        self.corrections: list[Correction] = [] if corrections is None else corrections
        self.track_index: Any = UNRESOLVED_TRACK_INDEX
        self.index: Any = None
        self.path = ''
        self.enclosing: dict[str, tuple[dict[str, Any], str]] = {}
        self.cache: dict[Any, Any] = {}

    @property
    def tracks(self) -> list[Any]:
        return get_records(self.files.get(PROJECT_FILE), 'tracks')

    def find_records(self, location: str) -> list[Any]:
        key = location, self.track_index
        if key not in self.cache:
            self.cache[key] = self._read_records(location)
        return self.cache[key]

    def _read_records(self, location: str) -> list[Any]:
        file_name, parts = split_location(location)
        value = self.files.get(file_name)
        for name, brackets in parts[:-1]:
            value = value.get(name) if isinstance(value, dict) else None
            if brackets:
                if not isinstance(value, list) or not is_integer(self.track_index) or not 0 <= self.track_index < len(value):
                    return []
                value = value[self.track_index]
        return get_records(value, parts[-1][0])

    def collect_numbers(self, location: str, key: str) -> set[int]:
        cached = location, key
        if cached not in self.cache:
            self.cache[cached] = {
                record[key]
                for record in self.find_records(location)
                if isinstance(record, dict) and is_integer(record.get(key))
            }
        return self.cache[cached]
