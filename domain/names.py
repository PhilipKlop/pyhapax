from ..definitions import NAME_REQUIREMENTS as NAME_REQUIREMENTS
from .errors import InvalidValueError, NameLookupError

MIN_NAME_LENGTH = NAME_REQUIREMENTS['min_length']
MAX_NAME_LENGTH = NAME_REQUIREMENTS['max_length']
ALLOWED_NAME_CHARACTERS = NAME_REQUIREMENTS['allowed_characters']


def find_by_name(objects, name, description):
    matches = [item for item in objects if item.name == name]
    if not isinstance(name, str) or len(matches) != 1:
        raise NameLookupError(f'Expected one {description} named {name!r}, found {len(matches)}')
    return matches[0]


def validate_name(name_description, text):
    if not isinstance(text, str) or len(text) < MIN_NAME_LENGTH:
        raise InvalidValueError(
            '%s has at least one character: hapaxOS\'s name editor does not save an empty name'
            % name_description
        )
    invalid_characters = sorted(
        set(character for character in text if character not in ALLOWED_NAME_CHARACTERS)
    )
    if invalid_characters:
        raise InvalidValueError(
            '%s uses the characters hapaxOS\'s name editor offers (A-Z, 0-9, _ - + and space); %r has %s'
            % (name_description, text, ''.join(invalid_characters))
        )
    if len(text) > MAX_NAME_LENGTH:
        raise InvalidValueError(
            '%s has at most %d characters, as in hapaxOS\'s name editor' % (name_description, MAX_NAME_LENGTH)
        )
    return text
