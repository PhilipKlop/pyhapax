from ..definitions import FORMAT_DEFINITION, get_table
from ..definitions.catalog import find_field_definition, rejects_unnamed_code
from ..storage import EventCollection
from .errors import InvalidValueError
from .events import PatternEvent
from .numbers import is_integer, validate_integer
from .pitch import MidiPitch, format_note_name
from .references import DRUM_LANE_COUNT
from .settings import Reference, Setting, StoredValue, SumConstraint, WritePolicy
from .values import (
    Index,
    IntegerRange,
    Latin1Text,
    NamedChoice,
    OrNone,
    OrText,
    validate_choice,
)

CV_GATE_OUTPUT_FIELD = find_field_definition(FORMAT_DEFINITION, 'drum_lanes', ('lanes', 'cv_gate_output'))
CV_GATE_OUTPUTS = get_table('LANE_CV_OUTPUTS')
TRACK_CHANNEL = 'TRACK CH'


class CvGateOutput:
    choices = tuple(CV_GATE_OUTPUTS.values())

    @classmethod
    def accept(cls, label, value):
        if not is_integer(value):
            return validate_choice('CV/GATE output', value, CV_GATE_OUTPUTS.values())
        validate_integer('CV/GATE output', value, 0, 65535)
        if rejects_unnamed_code(CV_GATE_OUTPUT_FIELD, value, CV_GATE_OUTPUTS):
            raise InvalidValueError(
                f'Unknown CV/GATE output code {value}. Choose from GATE 1 to GATE 4, CV 1 to CV 4 or CV/G 1 to CV/G 4'
            )
        return value

    @classmethod
    def find_fault(cls, label, value):
        return None


class DrumLane:
    __slots__ = ('_track', '_index')

    _location = 'project.dat tracks[].drum_lanes.lanes[]'

    name = Setting(must_be=Latin1Text(), write_policy=WritePolicy.CHECK_ENCODING)
    note = Setting(must_be=MidiPitch)
    input = Setting(must_be=OrText('LINKED', MidiPitch), write_policy=WritePolicy.PRESERVE_VALUE)
    cv_gate_output = Setting(must_be=CvGateOutput, write_policy=WritePolicy.CHECK_ENCODING)
    _stored_channel = Setting(key='output_channel', must_be=NamedChoice('LANE_OUTPUT_CHANNELS'))
    _channel = OrNone(IntegerRange(1, 16))

    @property
    def track(self):
        return self._track

    @property
    def index(self):
        return self._index

    def __init__(self, track, index):
        self._track = track
        self._index = index

    def __repr__(self):
        return '<Lane %d %s, OUT NOTE %s>' % (self.index, self.name, format_note_name(self.note))

    @property
    def raw(self):
        return self.track.raw['drum_lanes']['lanes'][self.index]

    @property
    def output_channel(self):
        channel = self._stored_channel
        if channel == TRACK_CHANNEL:
            return self.track.channel
        if channel not in get_table('LANE_OUTPUT_CHANNELS').values():
            raise InvalidValueError(f'Unknown drum output channel {channel!r}. Expected TRACK CH or CH01 to CH16')
        return int(channel[2:])

    @output_channel.setter
    def output_channel(self, value):
        channel = self._channel.accept('Channel', value)
        self._stored_channel = TRACK_CHANNEL if channel is None else 'CH%02d' % channel
        self.raw['cv_gate_output'] = None

    @property
    def note_name(self):
        return format_note_name(self.note)

    @staticmethod
    def _resolve_reference(hit, value):
        return resolve_drum_lane(hit.pattern.track, value)

    @staticmethod
    def _follow_reference(hit, value):
        track = hit.pattern.track
        return DrumLane(track, validate_integer('Drum lane', value, 0, len(track.raw['drum_lanes']['lanes']) - 1))

    def _iter_referrers(self):
        for pattern in self.track.patterns:
            for hit in pattern.hits:
                if hit.raw['lane'] == self.index:
                    yield hit


def resolve_drum_lane(track, lane):
    if isinstance(lane, str):
        lane = track.get_lane_by_name(lane)
    if isinstance(lane, DrumLane) and lane.track is track:
        lane = lane.index
    return validate_integer('Drum lane', lane, 0, len(track.drum_lanes) - 1)


class HitLane(Reference):
    def __set__(self, hit, value):
        previous = hit.raw[self.key]
        super().__set__(hit, value)
        if previous != hit.raw[self.key]:
            hit._replace_conflicting_events()


class Hit(PatternEvent):
    __slots__ = ()

    _type_name = 'hit'

    _location = 'drums.dat tracks[].patterns[].hits[]'
    _collection = EventCollection.HITS

    lane = HitLane(DrumLane, lookup=Index(DRUM_LANE_COUNT))
    transpose = Setting(must_be=IntegerRange(), label='Drum hit transposition in semitones')
    pitch = SumConstraint(lane.get_referenced_setting(DrumLane.note), transpose, must_be=MidiPitch)
    original_velocity = StoredValue[int]()

    def __repr__(self):
        return '<Hit %s at %g sixteenth notes, velocity %d>' % (
            self.lane.name,
            self.position_in_sixteenth_notes,
            self.velocity,
        )
