from bisect import insort_right
from copy import deepcopy
from enum import Enum
from operator import itemgetter


class EventCollection(Enum):
    NOTES = 'notes'
    HITS = 'hits'
    MPE_NOTES = 'mpe_notes'

    @property
    def file_name(self):
        return EVENT_FILES[self]

    @property
    def event_key(self):
        return 'hits' if self is EventCollection.HITS else 'notes'

    @property
    def location(self):
        return f'{self.file_name} tracks[].patterns[].{self.event_key}[]'


EVENT_FILES = {
    EventCollection.NOTES: 'notes.dat',
    EventCollection.HITS: 'drums.dat',
    EventCollection.MPE_NOTES: 'mpe.dat',
}
AUTOMATION_FILE = 'autom.dat'
PROJECT_FILE = 'project.dat'


def get_records(parent, key):
    records = parent.get(key) if isinstance(parent, dict) else None
    return records if isinstance(records, list) else []


def find_group(groups, key, index):
    return next((group for group in groups if isinstance(group, dict) and group.get(key) == index), None)


def get_or_create_group(groups, index_key, index, items_key):
    for group in groups:
        if group[index_key] == index:
            return group[items_key]
    items = []
    insort_right(groups, {index_key: index, items_key: items}, key=itemgetter(index_key))
    return items


class ProjectData:
    __slots__ = ('files',)

    def __init__(self, files):
        self.files = files

    @property
    def settings(self):
        return self.files.get(PROJECT_FILE, {})

    def get_tracks(self, file_name):
        return get_records(self.files.get(file_name), 'tracks')

    def _find_pattern(self, file_name, track_index, pattern_index):
        track = find_group(self.get_tracks(file_name), 'track', track_index)
        return find_group(get_records(track, 'patterns'), 'pattern', pattern_index)

    def get_events(self, collection, track_index, pattern_index):
        pattern = self._find_pattern(collection.file_name, track_index, pattern_index)
        return get_records(pattern, collection.event_key)

    def get_or_create_events(self, collection, track_index, pattern_index):
        tracks = self.files[collection.file_name]['tracks']
        patterns = get_or_create_group(tracks, 'track', track_index, 'patterns')
        return get_or_create_group(patterns, 'pattern', pattern_index, collection.event_key)

    def discard_events(self, collection, track_index, pattern_index):
        tracks = self.get_tracks(collection.file_name)
        track = find_group(tracks, 'track', track_index)
        if track is None:
            return
        patterns = track['patterns']
        patterns[:] = [pattern for pattern in patterns if pattern['pattern'] != pattern_index]
        if not patterns:
            tracks.remove(track)

    def get_lanes(self, track_index):
        track = find_group(self.get_tracks(AUTOMATION_FILE), 'track', track_index)
        return get_records(track, 'lanes')

    def get_or_create_lanes(self, track_index):
        return get_or_create_group(self.files[AUTOMATION_FILE]['tracks'], 'track', track_index, 'lanes')

    def discard_empty_lane_group(self, track_index):
        tracks = self.get_tracks(AUTOMATION_FILE)
        track = find_group(tracks, 'track', track_index)
        if track is not None and not track['lanes']:
            tracks.remove(track)

    def replace_track_events(self, track_index, source, source_index, collection):
        for file_name, key in ((collection.file_name, 'patterns'), (AUTOMATION_FILE, 'lanes')):
            original = find_group(source.get_tracks(file_name), 'track', source_index)
            contents = get_records(original, key)
            tracks = self.files[file_name]['tracks']
            tracks[:] = [track for track in tracks if track['track'] != track_index]
            if contents:
                get_or_create_group(tracks, 'track', track_index, key).extend(deepcopy(contents))

    def iter_event_lists(self, collection, track_index=None, pattern_index=None):
        for track in self.get_tracks(collection.file_name):
            if track_index is not None and track.get('track') != track_index:
                continue
            for pattern in get_records(track, 'patterns'):
                if pattern_index is None or pattern.get('pattern') == pattern_index:
                    yield get_records(pattern, collection.event_key)

    def iter_automation_points(self, track_index=None, pattern_index=None):
        for track in self.get_tracks(AUTOMATION_FILE):
            if track_index is not None and track.get('track') != track_index:
                continue
            for lane in get_records(track, 'lanes'):
                for index, pattern in enumerate(get_records(lane, 'patterns')):
                    if pattern_index is None or index == pattern_index:
                        yield get_records(pattern, 'points')
