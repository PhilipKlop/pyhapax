from collections.abc import Iterator
from typing import Any

from .arrangement import Section, SongEntry
from .automation import AutomationLane, AutomationPoint, LanePattern
from .drums import DrumLane, Hit
from .effects import Effect
from .events import (
    MpeNote,
    Note,
    PatternEvents,
    PitchbendPoint,
    PressurePoint,
    TimbrePoint,
    TrackEvents,
)
from .locations import get_location
from .modulation import MatrixRow, ProjectLfo
from .pattern_settings import PatternSettings
from .project_settings import ProjectSettings
from .routing import TrackOutput
from .settings import Declaration
from .track_settings import Assignment, HeldNote, InstrumentDefault, TrackSettings

RECORD_CLASSES = (
    ProjectSettings,
    ProjectLfo,
    TrackSettings,
    HeldNote,
    TrackOutput,
    DrumLane,
    PatternSettings,
    Section,
    SongEntry,
    Effect,
    Assignment,
    MatrixRow,
    InstrumentDefault,
    TrackEvents,
    PatternEvents,
    Note,
    Hit,
    MpeNote,
    PitchbendPoint,
    TimbrePoint,
    PressurePoint,
    AutomationLane,
    LanePattern,
    AutomationPoint,
)


def get_locations(record_class: type) -> tuple[str, ...]:
    location = get_location(record_class)
    return (location,) if isinstance(location, str) else location


def get_declarations(record_class: type) -> tuple[Declaration, ...]:
    attributes: dict[str, Any] = {}
    for ancestor in reversed(record_class.__mro__):
        attributes.update(vars(ancestor))
    return tuple(value for value in attributes.values() if isinstance(value, Declaration))


def iter_declarations() -> Iterator[tuple[str, Declaration]]:
    for record_class in RECORD_CLASSES:
        for location in get_locations(record_class):
            for declaration in get_declarations(record_class):
                yield location, declaration
