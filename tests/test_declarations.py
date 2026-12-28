from editing_case import EditingCase
from pyhapax import DomainError, InvalidValueError
from pyhapax.domain.drums import DrumLane, Hit
from pyhapax.domain.records import iter_declarations
from pyhapax.domain.settings import WritePolicy


class DeclarationTests(EditingCase):
    def setUp(self):
        super().setUp()
        self.track.set_type('DRUM')
        self.lane = self.track.drum_lanes[7]
        self.lane.note = 36
        self.hit = self.pattern.add_hit(7, position_in_ticks=0)

    def test_every_change_to_a_hit_pitch_reads_one_declaration(self):
        self.hit.transpose = 91
        self.assertEqual(self.hit.pitch, 127)
        self.track.drum_lanes[6].note = 37
        for holder, field, value in (
            (self.hit, 'transpose', 92),
            (self.hit, 'transpose', -37),
            (self.hit, 'lane', 6),
            (self.lane, 'note', 37),
        ):
            with self.subTest(field=field, value=value):
                before = self.project.to_dict()
                with self.assertRaises(InvalidValueError):
                    setattr(holder, field, value)
                self.assertEqual(self.project.to_dict(), before)
        self.hit.raw['transpose'] = 92
        issue, = self.project.validate()
        self.assertEqual(issue.path, 'drums.dat tracks.0.patterns.0.hits.0.transpose')

    def test_an_edit_and_a_document_read_the_same_limits(self):
        for setting, first, last in (
            (Hit.velocity, 0, 127),
            (Hit.chance, 0, 100),
            (Hit.length_in_ticks, 0, 65535),
            (DrumLane.note, 0, 127),
        ):
            for value in (first, last):
                self.assertEqual(setting.accept(value), value)
                self.assertFalse(setting.iter_faults({setting.key: value}, None))
            for value in (first - 1, last + 1):
                with self.subTest(setting=setting.key, value=value):
                    with self.assertRaises(InvalidValueError):
                        setting.accept(value)
                    self.assertTrue(setting.iter_faults({setting.key: value}, None))

    def test_every_edit_constraint_accepts_and_rejects_through_the_public_property(self):
        project = self.project
        track = self.track
        pattern = self.pattern
        section = project.add_section('VERSE')
        entry = project.song.append_section(section, duration_in_bars=1)
        poly, mpe = project.tracks[1:3]
        mpe.set_type('MPE')
        note = poly.current_pattern.add_note(60, position_in_ticks=0)
        mpe_note = mpe.current_pattern.add_note(60, position_in_ticks=0)
        point = track.add_cc_automation_lane(74).add_point(0, position_in_ticks=0, value=50)
        tested = set()

        def check(setting_owner, location=None, **cases):
            for name, (valid, invalid) in cases.items():
                with self.subTest(owner=type(setting_owner).__name__, property=name):
                    setattr(setting_owner, name, valid)
                    previous = getattr(setting_owner, name)
                    with self.assertRaises(DomainError):
                        setattr(setting_owner, name, invalid)
                    self.assertEqual(getattr(setting_owner, name), previous)
                    tested.add((location or setting_owner._location, name))

        switch = (True, 256)
        label = ('BASS', 'A\x00B')
        check(project, bpm=(520, 520.1), key=('C', 'H'), scale=('CHROMATIC', 'UNKNOWN'),
              scale_mode=('OFF', 'UNKNOWN'), quantize=('1/16', '1/8'), pattern_sync=('1 BAR', 256))
        for name in ('lfo_a', 'lfo_b'):
            check(getattr(project, name), f'project.dat {name}', sync=switch, rate=('1/4', 'UNKNOWN'), free_rate=(255, 256),
                  phase=(-32768, -32769), level=(255, 256))
        check(track, name=label, muted=switch, live_page=('LIVE SCALE', 256), live_view=('KEY', 256),
              live_first_lane=(8, 9), new_note_math=('OFF', 'UNKNOWN'), new_note_roll=('OFF', 'UNKNOWN'),
              follow_project_scale=switch, mono_edit=switch, program_change_pre_send=switch,
              instrument_definition=('SYNTH.TXT', 'A\x00B'), quantize_strength=(255, 256),
              follow_tr16_transpose=switch, step_resolution=('X1', 'UNKNOWN'),
              chord_modifiers=([2] * 8, [2] * 9))
        check(project.tracks[15], tr16_transpose=('OFF', 'UNKNOWN'))
        check(self.lane, name=label, input=('LINKED', 128), cv_gate_output=('GATE 1', 'GATE 5'))
        check(pattern, trigger_mode=('FREE', 'UNKNOWN'), root_note=(127, 128), color=(16, 17),
              program_change=(128, 0), bank_msb=(-128, -129), bank_lsb=(255, 256),
              program_change_send_mode=('ALWAYS', 'UNKNOWN'))
        check(section, name=label)
        check(entry, duration_in_sixteenth_notes=(65535, 65536))
        check(track.matrix_rows[0], consume=switch, polarity=('+', 256),
              depth=(200, float('nan')), offset=(6553.5, 6553.6))
        for event in (note, mpe_note, self.hit, point):
            check(event, position_in_ticks=(65535, 65536))
        for event in (note, mpe_note, self.hit):
            check(event, muted=(True, 1))
        for event in (note, mpe_note):
            check(event, infinite=(True, 1))

        expected = {
            (location, rule.key)
            for location, rule in iter_declarations()
            if rule.write_policy is not WritePolicy.VALIDATE
        }
        self.assertEqual(tested, expected)
