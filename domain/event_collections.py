from bisect import bisect_left, bisect_right, insort_right
from operator import itemgetter

from .errors import DetachedObjectError, InvalidValueError
from .numbers import is_integer, validate_integer
from .pitch import NOTE_NAMES_BY_MIDI_NUMBER

get_position_in_ticks = itemgetter('position_in_ticks')


def resolve_index(items, value, label):
    if is_integer(value):
        return validate_integer(label, value, 0, len(items) - 1)
    for index, item in enumerate(items):
        if item is value:
            return index
    raise InvalidValueError(f'Expected a {label} of this project or an index from 0 to {len(items) - 1}. Got {value!r}')


def insert_event(events, event):
    insort_right(events, event, key=get_position_in_ticks)


def require_attached(record, records, type_name):
    if not any(item is record for item in records):
        raise DetachedObjectError(f'This {type_name} no longer belongs to the project')
    return record


def get_event_key(event):
    if 'lane' in event:
        return event['position_in_ticks'], event['lane']
    pitch = event['pitch']
    if pitch in NOTE_NAMES_BY_MIDI_NUMBER:
        pitch = NOTE_NAMES_BY_MIDI_NUMBER.index(pitch)
    return event['position_in_ticks'], pitch


def find_events_at_tick(events, tick):
    start = bisect_left(events, tick, key=get_position_in_ticks)
    end = bisect_right(events, tick, lo=start, key=get_position_in_ticks)
    return events[start:end]


def find_replaced_events(events, incoming_events):
    replacement_by_key = {get_event_key(event): event for event in incoming_events}
    return [
        event
        for event in events
        if replacement_by_key.get(get_event_key(event), event) is not event
    ]


def replace_conflicting_events(project, events, incoming_events):
    replaced = find_replaced_events(events, incoming_events)
    if replaced:
        remove_events(events, replaced)
        project._revision += 1
    return replaced


def remove_events(events, removed):
    identities = {id(event) for event in removed}
    events[:] = [event for event in events if id(event) not in identities]


def remove_event(events, event, type_name):
    for index, candidate in enumerate(events):
        if candidate is event:
            del events[index]
            return
    raise DetachedObjectError(f'This {type_name} no longer belongs to the project')
