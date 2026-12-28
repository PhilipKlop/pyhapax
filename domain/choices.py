from types import MappingProxyType

from ..definitions import RELEASE, get_table
from .automation import DESTINATION_LABELS, LanePattern
from .drums import DrumLane, Hit
from .errors import NameLookupError
from .events import EXPRESSION_CURVE_NAMES, Note
from .modulation import MatrixRow, ProjectLfo
from .pattern_settings import PatternSettings
from .pitch import NOTE_NAMES_BY_MIDI_NUMBER
from .project_settings import ProjectSettings
from .references import INVALID_MATRIX_DESTINATIONS
from .routing import DIN_PORTS, USB_PORTS
from .timing import TIME_SIGNATURE_DENOMINATORS
from .track_settings import TrackSettings
from .track_types import AFTR as AFTR
from .track_types import DRUM as DRUM
from .track_types import MPE as MPE
from .track_types import POLY as POLY
from .track_types import TRACK_TYPES as TRACK_TYPES


def collect_setting_values():
    named = {
        'project': (
            ProjectSettings.key,
            ProjectSettings.scale,
            ProjectSettings.scale_mode,
            ProjectSettings._stored_quantize,
            ProjectSettings.pattern_mode,
            ProjectSettings.pattern_sync,
        ),
        'track': (
            TrackSettings.live_scale,
            TrackSettings.live_play,
            TrackSettings.live_jump,
            TrackSettings.live_page,
            TrackSettings.live_view,
            TrackSettings._stored_step_resolution,
            TrackSettings.new_note_math,
            TrackSettings.new_note_roll,
            TrackSettings.quantize,
            TrackSettings.tr16_transpose,
        ),
        'pattern': (
            PatternSettings.run_mode,
            PatternSettings.trigger_mode,
            PatternSettings.program_change_send_mode,
            PatternSettings.follow_action_1,
            PatternSettings.follow_action_2,
        ),
        'note': (Note.math, Note.roll),
        'hit': (Hit.math, Hit.roll),
        'lfo': (ProjectLfo.waveform, ProjectLfo.rate),
        'matrix': (MatrixRow.polarity,),
        'automation': (LanePattern.max_rate,),
    }
    settings = {
        f'{owner}.{setting.key}': setting.must_be.choices
        for owner, declared in named.items()
        for setting in declared
    }
    midi_inputs = (*DIN_PORTS[:2], *USB_PORTS)
    settings.update(
        {
            'project.time_signature': tuple(
                (numerator, denominator)
                for numerator in range(1, 256)
                for denominator in TIME_SIGNATURE_DENOMINATORS
            ),
            'track.type': TRACK_TYPES,
            'track.live_key': NOTE_NAMES_BY_MIDI_NUMBER,
            'track.live_first_lane': (0, 8),
            'track.chord_modifiers': (None, *(int(code) for code in get_table('CHORD_MODIFIERS'))),
            'track.midi_input': (*midi_inputs, *get_table('INPUT_TYPES').values()),
            'track.mpe_input': (*midi_inputs, 'NONE'),
            'track.mpe_zone': tuple(get_table('MPE_ZONES')),
            'track.midi_output': (*DIN_PORTS, *USB_PORTS),
            'track.input_channel': (*range(1, 17), 'ALL'),
            'track.cv_output': tuple(value for value in get_table('OUTPUT_TYPES') if value != 'MIDI'),
            'track.assignment': (None, *DESTINATION_LABELS),
            'track.instrument_default': DESTINATION_LABELS,
            'pattern.color': tuple(range(1, 1 + len(get_table('PATTERN_COLOR_LEVELS')))),
            'pattern.root_note': NOTE_NAMES_BY_MIDI_NUMBER,
            'note.pitch': NOTE_NAMES_BY_MIDI_NUMBER,
            'mpe_note.curve': EXPRESSION_CURVE_NAMES,
            'aftr_note.curve': ('pressure',),
            'drum_lane.note': NOTE_NAMES_BY_MIDI_NUMBER,
            'drum_lane.input': ('LINKED', *NOTE_NAMES_BY_MIDI_NUMBER),
            'drum_lane.output_channel': (None, *range(1, 17)),
            'drum_lane.cv_gate_output': DrumLane.cv_gate_output.must_be.choices,
            'effect.type': tuple(RELEASE['effect_parameter_defaults']),
            'effect.destination': (None, *DESTINATION_LABELS),
            'matrix.lfo': tuple(get_table('LFO_NAMES')),
            'matrix.source': (
                None,
                'CC',
                'CV IN',
                'LFO',
                'AFTERTOUCH',
                'PITCHBEND',
                'KEYTRACKING',
                'VELOCITY',
                'FILL',
            ),
            'matrix.destination': (None,) + tuple(
                label for label in DESTINATION_LABELS if label not in INVALID_MATRIX_DESTINATIONS
            ),
            'automation.bits': tuple(get_table('NRPN_BIT_DEPTHS')),
            'automation.destination': DESTINATION_LABELS,
        }
    )
    return MappingProxyType(dict(sorted(settings.items())))


SETTING_VALUES = collect_setting_values()
LIVE_SCALES = SETTING_VALUES['track.live_scale']
PROJECT_SCALES = SETTING_VALUES['project.scale']
EFFECT_TYPES = SETTING_VALUES['effect.type']


def get_setting_values(setting: str) -> tuple:
    try:
        return SETTING_VALUES[setting]
    except (KeyError, TypeError) as error:
        raise NameLookupError(f'Unknown enumerated setting {setting!r}') from error
