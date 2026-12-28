import difflib
from collections.abc import Callable, Collection
from typing import Any

from ..definitions import NAME_REQUIREMENTS as NAME_REQUIREMENTS
from .errors import InvalidValueError, NameLookupError

MIN_NAME_LENGTH = NAME_REQUIREMENTS['min_length']
MAX_NAME_LENGTH = NAME_REQUIREMENTS['max_length']
ALLOWED_NAME_CHARACTERS = NAME_REQUIREMENTS['allowed_characters']


def find_closest_name(name, names):
    by_text = {str(candidate).upper(): candidate for candidate in names if candidate is not None}
    matches = difflib.get_close_matches(str(name).upper(), list(by_text), 1)
    return by_text[matches[0]] if matches else None


def describe_choices(value: Any, choices: Collection[Any], render: Callable = repr) -> str:
    if len(choices) > 16:
        closest = find_closest_name(value, choices) if isinstance(value, str) else None
        if closest is not None:
            return f'The closest match is {render(closest)}'
        return 'Examples of valid values include ' + ', '.join(map(render, tuple(choices)[:4]))
    return 'Choose from ' + ', '.join(map(render, choices))


def find_by_name(objects, name, description):
    matches = [item for item in objects if item.name == name]
    if not isinstance(name, str) or len(matches) != 1:
        raise NameLookupError(f'Expected one {description} named {name!r}, found {len(matches)}')
    return matches[0]


def validate_project_folder_name(text):
    if not isinstance(text, str) or len(text) < MIN_NAME_LENGTH:
        raise InvalidValueError('The project folder name cannot be empty')
    invalid_characters = sorted(set(text).difference(ALLOWED_NAME_CHARACTERS))
    if invalid_characters:
        characters = ', '.join(map(repr, invalid_characters))
        raise InvalidValueError(
            f'The project folder name {text!r} contains unsupported characters ({characters}). '
            'Use uppercase letters A-Z, digits 0-9, underscores, hyphens, plus signs or spaces'
        )
    if len(text) > MAX_NAME_LENGTH:
        raise InvalidValueError(
            f'The project folder name {text!r} has {len(text)} characters. Use at most {MAX_NAME_LENGTH}'
        )
    if text.endswith(' '):
        raise InvalidValueError(
            f'Remove the trailing spaces from {text!r}. The Hapax saves the project in the folder {text.rstrip()!r}'
        )
    return text
