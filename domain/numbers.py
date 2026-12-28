from ..definitions.catalog import is_integer as is_integer
from ..definitions.catalog import is_number as is_number
from .errors import InvalidValueError

MIDI_DATA_LIMITS = (0, 127)
MIDI_CHANNEL_LIMITS = (1, 16)


def require_iterable(label, values):
    if not isinstance(values, (str, bytes, dict)):
        try:
            return iter(values)
        except TypeError:
            pass
    raise InvalidValueError(f'Expected a sequence of {label}')


def validate_integer(label, value, minimum, maximum, *, unit=''):
    if not is_integer(value) or not minimum <= value <= maximum:
        units = f' {unit}' if unit else ''
        raise InvalidValueError(f'{label} must be an integer between {minimum} and {maximum}{units}. Got {value!r}')
    return value
