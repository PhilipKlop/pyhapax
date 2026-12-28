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


def validate_integer(label, value, minimum, maximum):
    if not is_integer(value) or not minimum <= value <= maximum:
        raise InvalidValueError(f'{label} must be an integer from {minimum} to {maximum}, got {value!r}')
    return value
