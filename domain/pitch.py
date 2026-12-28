import re
from dataclasses import dataclass

from ..definitions import get_table
from .errors import InvalidValueError
from .numbers import MIDI_DATA_LIMITS, is_integer, validate_integer
from .values import IntegerRange

PITCH_CLASS_NAMES = get_table('PITCH_CLASS_NAMES')
NOTE_PATTERN = re.compile(r'([A-G])([#B]?)(\d{1,2})')
LETTER_SEMITONES = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}
ACCIDENTALS = {'': 0, '#': 1, 'B': -1}
NOTE_NAMES_BY_MIDI_NUMBER = tuple(get_table('JSON_NOTE_NAMES'))


@dataclass(frozen=True)
class MidiPitch:
    limits = MIDI_DATA_LIMITS
    number: int

    def __post_init__(self) -> None:
        validate_integer('MIDI pitch', self.number, *MIDI_DATA_LIMITS)

    def transpose(self, semitones):
        if not is_integer(semitones):
            raise InvalidValueError(f'Transposition must be a whole number of semitones. Got {semitones!r}')
        result = self.number + semitones
        try:
            return MidiPitch(result)
        except InvalidValueError:
            minimum, maximum = self.limits
            raise InvalidValueError(
                f'Transposing MIDI note {self.number} by {semitones:+d} '
                f'{"semitone" if abs(semitones) == 1 else "semitones"} would produce '
                f'{result}, outside the MIDI note range of {minimum} to {maximum}'
            ) from None

    @classmethod
    def accept(cls, label: str, value) -> int:
        return parse_note_number(value)

    @classmethod
    def find_fault(cls, label: str, value) -> str | None:
        return IntegerRange(*MIDI_DATA_LIMITS).find_fault(label, value)


class PitchName:
    @classmethod
    def accept(cls, label: str, value) -> str:
        return format_note_name(parse_note_number(value))

    @classmethod
    def find_fault(cls, label: str, value) -> str | None:
        return MidiPitch.find_fault(label, value)


def get_pitch_code(value):
    if isinstance(value, str):
        if value not in NOTE_NAMES_BY_MIDI_NUMBER:
            raise InvalidValueError(f'Use a Hapax note name such as C5, F#3 or Bb2. Got {value!r}')
        return NOTE_NAMES_BY_MIDI_NUMBER.index(value)
    return value


def format_note_name(pitch: int) -> str:
    return '%s%d' % (PITCH_CLASS_NAMES[pitch % 12], pitch // 12)


def parse_note_number(pitch) -> int:
    if is_integer(pitch):
        number = pitch
    elif not isinstance(pitch, str):
        raise InvalidValueError(f'Pitch must be a note name such as C5 or a MIDI note number from 0 to 127. Got {pitch!r}')
    else:
        match = NOTE_PATTERN.fullmatch(pitch.strip().upper().replace(' ', ''))
        if not match:
            raise InvalidValueError(
                f'{pitch!r} is not a note name. Use a letter and octave, such as C5, F#3 or Bb2'
            )
        letter, accidental, octave = match.groups()
        number = int(octave) * 12 + LETTER_SEMITONES[letter] + ACCIDENTALS[accidental]
    try:
        return MidiPitch(number).number
    except InvalidValueError as error:
        raise InvalidValueError(f'Pitch {pitch!r} is outside MIDI notes 0 to 127 (C0 to G10)') from error
