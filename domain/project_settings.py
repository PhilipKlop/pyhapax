from ..storage import EventCollection
from .memory import MemoryPool
from .references import TRACK_COUNT
from .settings import ListElements, MaximumItemCount, Setting, WritePolicy
from .timing import TimeSignature
from .values import Index, NamedChoice, RequiredNamedChoice, Tempo

MAX_SECTIONS = 256


MEMORY_POOLS = (
    MemoryPool('notes_and_hits', counts=(EventCollection.NOTES.location, EventCollection.HITS.location)),
    MemoryPool('mpe_notes', counts=(EventCollection.MPE_NOTES.location,)),
    MemoryPool('curve_points', counts=(EventCollection.MPE_NOTES.location + '.curves{}.points[]',)),
    MemoryPool('automation_points', counts=('autom.dat tracks[].lanes[].patterns[].points[]',)),
)


class ProjectSettings:
    __slots__ = ()
    raw: dict

    _location = 'project.dat'

    bpm = Setting(must_be=Tempo(0.1, 520.0), write_policy=WritePolicy.PRESERVE_VALUE)
    _stored_time_signature = Setting(key='time_signature', must_be=TimeSignature)
    key = Setting(must_be=NamedChoice('PITCH_CLASS_NAMES'), write_policy=WritePolicy.PRESERVE_VALUE)
    scale = Setting(must_be=NamedChoice('SCALES'), label='Project scale', write_policy=WritePolicy.PRESERVE_VALUE)
    scale_mode = Setting(must_be=NamedChoice('SCALE_MODES'), write_policy=WritePolicy.PRESERVE_VALUE)
    _stored_quantize = Setting(key='quantize', must_be=NamedChoice('QUANTIZE'), write_policy=WritePolicy.PRESERVE_VALUE)
    pattern_mode = Setting(must_be=RequiredNamedChoice('PATTERN_MODES'), label='pattern mode')
    pattern_sync = Setting(must_be=NamedChoice('PATTERN_SYNC', or_code_up_to=255), write_policy=WritePolicy.PRESERVE_VALUE)
    _track_indices = ListElements(key='track_order', each_must_be=Index(TRACK_COUNT))
    _section_count = MaximumItemCount(key='sections', max_items=MAX_SECTIONS, item_name='sections')
    _notes_and_hits, _mpe_notes, _curve_points, _automation_points = MEMORY_POOLS
