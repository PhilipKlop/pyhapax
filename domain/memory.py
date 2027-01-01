from collections import Counter

from ..definitions import MEMORY_POOLS
from ..storage import EventCollection
from ..storage.project_data import get_records
from .errors import CapacityError
from .messages import format_message
from .settings import Declaration


class MemoryPool(Declaration):
    def __init__(self, pool: str, *, counts: tuple[str, ...]) -> None:
        super().__init__(pool)
        self.counts = counts

    @property
    def max_items(self) -> int:
        return MEMORY_POOLS[self.key]['max_elements'] - 1

    def find_fault(self, count: int) -> str | None:
        if count <= self.max_items:
            return None
        return format_message('memory_full', maximum=self.max_items, count=count)


def count_curve_points(notes):
    return sum(
        len(get_records(curve, 'points'))
        for note in notes
        if isinstance(note, dict) and isinstance(note.get('curves'), dict)
        for curve in note['curves'].values()
    )


def count_events(collection, events, include_curves=True):
    if collection is not EventCollection.MPE_NOTES:
        return Counter(notes_and_hits=len(events))
    counts = Counter(mpe_notes=len(events))
    if include_curves:
        counts['curve_points'] = count_curve_points(events)
    return counts


def count_project_events(data, track_index=None, pattern_index=None, collection=None, pools=None):
    counts = Counter()
    collections = (collection,) if collection is not None else EventCollection
    for source in collections:
        if pools is not None:
            if source is EventCollection.MPE_NOTES and not ('curve_points' in pools or 'mpe_notes' in pools):
                continue
            if source is not EventCollection.MPE_NOTES and 'notes_and_hits' not in pools:
                continue
        for events in data.iter_event_lists(source, track_index, pattern_index):
            counts.update(count_events(source, events, pools is None or 'curve_points' in pools))
    if pools is None or 'automation_points' in pools:
        counts['automation_points'] = sum(
            len(points) for points in data.iter_automation_points(track_index, pattern_index)
        )
    return counts


def iter_capacity_faults(pools, counts):
    for pool in pools:
        message = pool.find_fault(counts[pool.key])
        if message is not None:
            yield pool.key, message


def check_capacity(data, pools, **additions):
    growth = {name: count for name, count in additions.items() if count > 0}
    if not growth:
        return
    current_counts = count_project_events(data, pools=growth)
    requested_counts = Counter({name: current_counts[name] + count for name, count in growth.items()})
    for name, message in iter_capacity_faults(pools, requested_counts):
        raise CapacityError(f'{name} {message}')
