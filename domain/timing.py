from dataclasses import dataclass
from fractions import Fraction

from ..definitions import TIMING_AND_DISPLAY_UNITS as TIMING_AND_DISPLAY_UNITS
from .errors import InvalidValueError
from .messages import format_message
from .numbers import is_integer, validate_integer

NUMERATOR_LABEL, DENOMINATOR_LABEL = 'Time signature numerator', 'Time signature denominator'
TIME_SIGNATURE_NUMERATOR_LIMITS = (1, 255)
TIME_SIGNATURE_DENOMINATORS = (1, 2, 4, 8, 16, 32, 64, 128, 256)
TICKS_PER_SIXTEENTH_NOTE = TIMING_AND_DISPLAY_UNITS['ticks_per_sixteenth_note']
TICKS_PER_WHOLE_NOTE = TIMING_AND_DISPLAY_UNITS['ticks_per_whole_note']
TICKS_PER_QUARTER_NOTE = TICKS_PER_WHOLE_NOTE // 4


@dataclass(frozen=True)
class TimeSignature:
    numerator: int
    denominator: int

    def __post_init__(self):
        validate_integer(NUMERATOR_LABEL, self.numerator, *TIME_SIGNATURE_NUMERATOR_LIMITS)
        if not is_integer(self.denominator) or self.denominator not in TIME_SIGNATURE_DENOMINATORS:
            raise InvalidValueError(
                format_message('wrong_denominator', label=DENOMINATOR_LABEL, value=repr(self.denominator))
            )

    def __str__(self):
        return f'{self.numerator}/{self.denominator}'

    @classmethod
    def accept(cls, label, value):
        if not isinstance(value, tuple) or len(value) != 2:
            raise InvalidValueError(f'Time signature must be a tuple such as (7, 8). Got {value!r}')
        return str(cls(*value))

    @classmethod
    def find_fault(cls, label, value):
        if not isinstance(value, str) or value.count('/') != 1:
            return None
        try:
            cls(*map(int, value.split('/')))
        except InvalidValueError as error:
            return str(error)
        except ValueError:
            return None
        return None


def calculate_sixteenth_notes_per_bar(numerator, denominator):
    return max(1, (numerator * 16 // denominator) & 0xFF)


def convert_units(value, multiplier, unit):
    if isinstance(value, (bool, str, bytes)):
        raise InvalidValueError(f'Expected a number to convert to {unit}. Got {value!r}')
    try:
        result = Fraction(str(value) if isinstance(value, float) else value) * multiplier
    except (ValueError, TypeError, OverflowError) as error:
        raise InvalidValueError(f'Expected a finite number to convert to {unit}. Got {value!r}') from error
    if result.denominator != 1:
        if isinstance(value, float) and round(result) / multiplier == value:
            return round(result)
        raise InvalidValueError(f'{value} converts to {result} {unit}. Choose a value that gives a whole number of {unit}')
    return int(result)


def resolve_ticks(project, label, ticks, sixteenths, beats, default=None):
    if ticks is None and sixteenths is None and beats is None and default is not None:
        return default
    if sum(value is not None for value in (ticks, sixteenths, beats)) != 1:
        raise InvalidValueError(f'Specify {label} in exactly one unit (ticks, sixteenth notes or beats)')
    if ticks is not None:
        return ticks
    if sixteenths is not None:
        return convert_units(sixteenths, TICKS_PER_SIXTEENTH_NOTE, 'ticks')
    return convert_units(beats, project.ticks_per_beat, 'ticks')


def resolve_window(
    pattern,
    start_in_ticks,
    start_in_sixteenth_notes,
    start_in_beats,
    end_in_ticks,
    end_in_sixteenth_notes,
    end_in_beats,
):
    start = resolve_ticks(
        pattern.project, 'start', start_in_ticks, start_in_sixteenth_notes, start_in_beats, 0
    )
    end = resolve_ticks(
        pattern.project, 'end', end_in_ticks, end_in_sixteenth_notes, end_in_beats, pattern.length_in_ticks
    )
    return start, end
