from typing import Any

MESSAGES = {
    'outside_range': 'must be between {minimum} and {maximum}, got {value}',
    'outside_integer_range': '{label} must be an integer between {minimum} and {maximum}. Got {value}',
    'outside_unit_range': '{label} must be an integer between {minimum} and {maximum} {unit}. Got {value}',
    'outside_percent_range': '{label} must be between {minimum}% and {maximum}% in increments of {increment}%. Got {value}',
    'boolean_for_number': 'must be a number, got {value}',
    'unsafe_value': '{reason}',
    'unknown_code': 'has unknown code {value}. {choices}',
    'all_choices': 'Choose from {choices}',
    'outside_choices': 'must be one of {choices}, got {value}',
    'outside_range_and_choices': 'must be 0 to {maximum}, {choices}, got {value}',
    'unsafe_switch': 'cannot use {value}. Choose true or false',
    'wrong_denominator': '{label} must be a power of two from 1 to 256. Got {value}',
    'wrong_index': 'must be {expected}, got {value}',
    'repeated_index': 'repeats {key} {number}',
    'missing_record': 'refers to missing {key} {value}',
    'too_many_items': '{count} items exceed the maximum of {maximum}',
    'memory_full': 'exceeds the project limit of {maximum} entries ({count} requested)',
    'outside_sum_range': 'gives {sum} {total} on {reference} {number} ({setting} {value}). Expected {minimum} to {maximum}',
    'between_sixteenth_notes': '{label} at tick {value} must fall on a sixteenth note (every {step} ticks)',
    'end_before_start': '{label} at tick {value} must be later than the start at tick {start}',
    'wrong_parameter_count': '{label} requires {expected} parameters, got {count}',
    'wrong_parameter_index': 'must be {expected} for {parameter}, got {value}',
    'boolean_for_parameter': 'must be a number for {parameter}, got {value}',
    'outside_parameter_range': 'must be between {minimum} and {maximum} for {parameter}, got {value}',
    'refused_destination': 'cannot use {type} as a MATRIX destination',
    'missing_effect': 'refers to effect {effect} but track {number} has no such effect',
    'missing_parameter': 'effect {effect} on track {number} has no parameter_index {index}',
    'converted_to_maximum': '{label} {value} exceeds the maximum of {maximum} and has been converted to {maximum}',
}


def format_message(name: str, **values: Any) -> str:
    return MESSAGES[name].format(**values)
