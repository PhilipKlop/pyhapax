from ..definitions.catalog import is_integer as is_integer
from ..definitions.catalog import is_number as is_number
from .errors import InvalidValueError
from .messages import format_message

MIDI_DATA_LIMITS = (0, 127)
MIDI_CHANNEL_LIMITS = (1, 16)


def require_iterable(label, values):
    if not isinstance(values, (str, bytes, dict)):
        try:
            return iter(values)
        except TypeError:
            pass
    raise InvalidValueError(f'Expected a sequence of {label}. Got {values!r}')


def validate_integer(label, value, minimum, maximum, *, unit=''):
    if not is_integer(value) or not minimum <= value <= maximum:
        name = 'outside_unit_range' if unit else 'outside_integer_range'
        raise InvalidValueError(
            format_message(name, label=label, minimum=minimum, maximum=maximum, unit=unit, value=repr(value))
        )
    return value
