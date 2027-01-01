from .pitch import PitchName
from .settings import LoopWindow, RecordIndex, Setting, StoredValue, WritePolicy
from .timing import TICKS_PER_SIXTEENTH_NOTE, resolve_window
from .values import IntegerRange, IntegerRangeWithExclusions, NamedChoice, OrNone

MAX_PATTERN_LENGTH_IN_SIXTEENTH_NOTES = 1023


class PatternSettings:
    __slots__ = ()
    raw: dict

    _location = 'project.dat tracks[].patterns[]'

    _stored_number = RecordIndex('number')
    _stored_length = Setting(
        key='length_in_sixteenth_notes',
        must_be=IntegerRange(1, MAX_PATTERN_LENGTH_IN_SIXTEENTH_NOTES),
        label='Pattern length in sixteenth notes',
    )
    run_mode = Setting(must_be=NamedChoice('RUN_MODES'))
    trigger_mode = Setting(must_be=NamedChoice('PATTERN_TRIGGER_MODES'), write_policy=WritePolicy.PRESERVE_VALUE)
    root_note = Setting(must_be=PitchName, write_policy=WritePolicy.PRESERVE_VALUE)
    color = Setting(must_be=IntegerRange(1, 16), label='Pattern colour', write_policy=WritePolicy.PRESERVE_VALUE)
    program_change = Setting(
        must_be=OrNone(IntegerRangeWithExclusions(-128, 128, unsafe=(0,), reason='Program change must be between 1 and 128. Got {value}')),
        label='Program change',
        write_policy=WritePolicy.CHECK_ENCODING,
    )
    bank_msb = Setting(must_be=OrNone(IntegerRange(-128, 127)), write_policy=WritePolicy.CHECK_ENCODING)
    bank_lsb = Setting(must_be=OrNone(IntegerRange(0, 255)), write_policy=WritePolicy.CHECK_ENCODING)
    program_change_send_mode = Setting(must_be=NamedChoice('PROGRAM_CHANGE_SEND_MODES'), write_policy=WritePolicy.PRESERVE_VALUE)
    follow_action_1 = Setting(must_be=NamedChoice('FOLLOW_ACTIONS'))
    follow_action_2 = Setting(must_be=NamedChoice('FOLLOW_ACTIONS'))
    follow_action_1_probability_in_percent = Setting(must_be=IntegerRange(0, 100))
    follow_length_in_sixteenth_notes = Setting(
        must_be=IntegerRange(0, MAX_PATTERN_LENGTH_IN_SIXTEENTH_NOTES)
    )
    length_set_by_hand = StoredValue[bool]()
    loop_start_in_ticks = StoredValue[int]()
    loop_end_in_ticks = StoredValue[int | None]()
    _loop = LoopWindow(
        start=loop_start_in_ticks,
        end=loop_end_in_ticks,
        within=_stored_length,
        step_in_ticks=TICKS_PER_SIXTEENTH_NOTE,
    )

    def set_loop(
        self,
        start_in_ticks=None,
        end_in_ticks=None,
        *,
        start_in_sixteenth_notes=None,
        end_in_sixteenth_notes=None,
        start_in_beats=None,
        end_in_beats=None,
    ) -> None:
        start, end = resolve_window(
            self,
            start_in_ticks,
            start_in_sixteenth_notes,
            start_in_beats,
            end_in_ticks,
            end_in_sixteenth_notes,
            end_in_beats,
        )
        if end_in_ticks is None and end_in_sixteenth_notes is None and end_in_beats is None:
            end = None
        end = self._loop.check(start, end, self.raw['length_in_sixteenth_notes'])
        self.raw.update(loop_start_in_ticks=start, loop_end_in_ticks=end)
