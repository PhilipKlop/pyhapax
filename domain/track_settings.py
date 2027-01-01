from .destinations import (
    Destination,
    DestinationValue,
    DestinationValueRole,
    EffectTrack,
    RepeatedDestinationWarning,
)
from .errors import InvalidValueError
from .numbers import require_iterable
from .pitch import PitchName
from .settings import ListElements, MaximumItemCount, RecordIndex, Setting, WritePolicy
from .values import (
    FixedPoint,
    IntegerOrNamedChoice,
    IntegerRange,
    IntegerRangeWithExclusions,
    Latin1Text,
    NamedChoice,
    OrNone,
    Switch,
    validate_choice,
)

MAX_HELD_NOTES = 16
MAX_CHORD_MODIFIERS = 8
MAX_INSTRUMENT_DEFAULTS = 8


class HeldNote:
    _location = 'project.dat tracks[].held_notes[]'

    channel = Setting(must_be=IntegerRange(1, 16), label='Channel')
    pitch = Setting(must_be=PitchName)
    velocity = Setting(must_be=IntegerRange(0, 127), label='Velocity')


class Assignment:
    _location = 'project.dat tracks[].effects.assign{}'

    destination = Destination(effects_on=EffectTrack.OWN_AND_NAMED, fills_record=True)


class InstrumentDefault:
    _location = 'project.dat track_lists[].[]'

    destination = Destination(effects_on=EffectTrack.NAMED, parameter_must_exist=True)
    value = DestinationValue(destination=destination, role=DestinationValueRole.INSTRUMENT_DEFAULT)
    repeated_destination = RepeatedDestinationWarning(destination=destination)


class TrackSettings:
    __slots__ = ()

    _location = 'project.dat tracks[]'

    _stored_number = RecordIndex('number')
    name = Setting(must_be=OrNone(Latin1Text()), write_policy=WritePolicy.CHECK_ENCODING)
    muted = Setting(must_be=Switch(), write_policy=WritePolicy.CHECK_ENCODING, read_as=bool)
    live_key = Setting(must_be=PitchName)
    live_scale = Setting(must_be=NamedChoice('SCALES'))
    live_play = Setting(must_be=NamedChoice('LIVE_PLAY'))
    live_jump = Setting(must_be=IntegerOrNamedChoice(9, 'LIVE_JUMPS'), label='Live jump in semitones')
    live_page = Setting(must_be=NamedChoice('LIVE_PAGES', or_code_up_to=255), write_policy=WritePolicy.PRESERVE_VALUE)
    live_view = Setting(must_be=NamedChoice('LIVE_VIEWS', or_code_up_to=255), write_policy=WritePolicy.PRESERVE_VALUE)
    live_first_lane = Setting(group='drum_lanes', must_be=IntegerRange(0, 8), write_policy=WritePolicy.PRESERVE_VALUE)
    live_velocity = Setting(must_be=IntegerRange(0, 127))
    live_pressure = Setting(must_be=IntegerRange(0, 127))
    live_timbre = Setting(must_be=IntegerRange(0, 127))
    new_note_utime_in_ticks = Setting(must_be=IntegerRange(-25, 24))
    new_note_velocity = Setting(must_be=IntegerRange(0, 127))
    new_note_chance = Setting(must_be=IntegerRange(0, 100))
    new_note_length_in_ticks = Setting(must_be=IntegerRange(1, 65535))
    new_note_math = Setting(must_be=NamedChoice('MATH'), write_policy=WritePolicy.PRESERVE_VALUE)
    new_note_roll = Setting(must_be=NamedChoice('ROLL'), write_policy=WritePolicy.PRESERVE_VALUE)
    elasticity = Setting(must_be=FixedPoint(100, 1, 65535, 'hundredths of a percent'), label='Elasticity')
    follow_project_scale = Setting(must_be=Switch(), write_policy=WritePolicy.CHECK_ENCODING)
    mono_edit = Setting(must_be=Switch(), write_policy=WritePolicy.CHECK_ENCODING)
    program_change_pre_send = Setting(must_be=Switch(), write_policy=WritePolicy.CHECK_ENCODING)
    instrument_definition = Setting(must_be=OrNone(Latin1Text()), write_policy=WritePolicy.CHECK_ENCODING)
    quantize = Setting(group='effects', must_be=NamedChoice('QUANTIZE'))
    quantize_strength = Setting(group='effects', must_be=IntegerRange(0, 255), write_policy=WritePolicy.CHECK_ENCODING)
    follow_tr16_transpose = Setting(group='effects', must_be=Switch(), write_policy=WritePolicy.CHECK_ENCODING)
    tr16_transpose = Setting(group='effects', must_be=NamedChoice('TR16_TRANSPOSE'), write_policy=WritePolicy.PRESERVE_VALUE)
    step_page = Setting(must_be=IntegerRange(0, 8190))
    _stored_step_resolution = Setting(
        key='step_resolution', must_be=NamedChoice('STEP_RESOLUTIONS'), label='Step resolution', write_policy=WritePolicy.PRESERVE_VALUE
    )
    _held_note_count = MaximumItemCount(key='held_notes', max_items=MAX_HELD_NOTES, item_name='held notes')
    _chord_modifiers = ListElements(
        key='chord_modifiers',
        each_must_be=OrNone(
            IntegerRangeWithExclusions(
                0,
                65535,
                unsafe=(511, 767, 65535),
                reason='Chord modifier must be between 0 and 65534 and cannot be 511 or 767. Got {value}',
            )
        ),
        label='Chord modifier',
    )
    _chord_modifier_count = MaximumItemCount(
        key='chord_modifiers', max_items=MAX_CHORD_MODIFIERS, item_name='chord modifiers', write_policy=WritePolicy.PRESERVE_VALUE
    )

    @property
    def step_resolution(self):
        return self._stored_step_resolution

    @step_resolution.setter
    def step_resolution(self, value):
        self._stored_step_resolution = value
        self.raw['step_page'] = 0

    @property
    def held_notes(self):
        return [(note['channel'], note['pitch'], note['velocity']) for note in self.raw['held_notes']]

    @held_notes.setter
    def held_notes(self, notes):
        replacement = []
        for index, note in enumerate(require_iterable('held notes', notes)):
            try:
                channel, pitch, velocity = note
            except (TypeError, ValueError) as error:
                raise InvalidValueError(
                    f'Held note {index} requires a channel, pitch and velocity. Got {note!r}'
                ) from error
            replacement.append(
                dict(
                    channel=HeldNote.channel.accept(channel),
                    pitch=HeldNote.pitch.accept(pitch),
                    velocity=HeldNote.velocity.accept(velocity),
                )
            )
        self._held_note_count.check_count(len(replacement))
        self.raw['held_notes'] = replacement

    @property
    def chord_modifiers(self):
        return self.raw['chord_modifiers'].copy()

    @chord_modifiers.setter
    def chord_modifiers(self, values):
        modifiers = list(require_iterable('chord modifiers', values))
        self._chord_modifier_count.check_count(len(modifiers))
        modifiers = self._chord_modifiers.accept(modifiers)
        while modifiers and modifiers[-1] is None:
            modifiers.pop()
        self.raw['chord_modifiers'] = modifiers

    def set_cv_output(self, output_type, number):
        if self.type == 'MPE':
            raise InvalidValueError(
                f'Track {self.number} is an MPE track. set_cv_output requires a POLY, DRUM or AFTR track'
            )
        validate_choice('Output', output_type, ('CV', 'GATE', 'CV/GATE'))
        self.raw['output'] = dict(
            type=output_type,
            number=IntegerRange(1, 4).accept('Output', number),
            zone='LOWER',
            member_channels=0,
            channel=self.raw['output']['channel'],
        )
