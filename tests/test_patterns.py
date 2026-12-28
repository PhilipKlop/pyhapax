from fractions import Fraction

from editing_case import EditingCase

from pyhapax import DetachedObjectError, DomainError


class PatternsTests(EditingCase):
    def test_direct_edits_replace_only_the_event_at_the_new_tick_and_pitch_or_lane(self):
        for track_type in ('POLY', 'MPE', 'AFTR', 'DRUM'):
            with self.subTest(track_type=track_type):
                self.track.set_type(track_type)
                self.pattern.clear()
                drums = track_type == 'DRUM'
                add_event = self.pattern.add_hit if drums else self.pattern.add_note
                first = add_event(1, position_in_ticks=0)
                second = add_event(2, position_in_ticks=0)
                third = add_event(1, position_in_ticks=48, velocity=23)
                if drums:
                    second.lane = 1
                else:
                    second.pitch = 1
                with self.assertRaises(DetachedObjectError):
                    _ = first.velocity
                third.position_in_beats = 0
                with self.assertRaises(DetachedObjectError):
                    _ = second.velocity
                self.assertEqual([event.velocity for event in self.pattern.select_events()], [23])

    def test_no_change_keeps_coincident_notes_from_an_existing_project(self):
        first = self.pattern.add_note(60, position_in_ticks=0)
        second = self.pattern.add_note(61, position_in_ticks=0)
        second.raw['pitch'] = first.name
        before = self.project.to_dict()
        self.pattern.shift(0)
        self.pattern.quantize(48)
        first.pitch = 60
        self.assertEqual(self.project.to_dict(), before)

    def test_quantization_uses_current_order_after_a_shift_wraps(self):
        self.pattern.add_note(60, position_in_ticks=0, velocity=20)
        self.pattern.add_note(60, position_in_ticks=2, velocity=30)
        selection = self.pattern.select_events()
        selection.shift(-1)
        selection.quantize(48)
        self.assertEqual([event.velocity for event in selection], [20])
        self.assertEqual([event.velocity for event in self.pattern.notes], [20])

    def test_quantization_preserves_the_later_selected_note_already_on_the_grid(self):
        self.pattern.add_note(60, position_in_ticks=47, velocity=20)
        self.pattern.add_note(60, position_in_ticks=48, velocity=30)
        self.pattern.quantize(48)
        self.assertEqual([note.velocity for note in self.pattern.notes], [30])

    def test_chord_transposition_moves_all_notes_before_replacing_any(self):
        for pitch in (60, 62, 64):
            self.pattern.add_note(pitch, position_in_ticks=0)
        self.pattern.transpose(2)
        self.assertEqual([note.pitch for note in self.pattern.notes], [62, 64, 66])

    def test_exact_musical_timing_and_event_order(self):
        self.project.time_signature = (7, 8)
        note = self.pattern.add_note(60, position_in_beats=2, length_in_sixteenth_notes=1.5)
        other = self.pattern.add_note(64, position_in_sixteenth_notes=1, length_in_beats=Fraction(1, 3))
        self.assertEqual((note.position_in_ticks, note.length_in_ticks, other.length_in_ticks), (192, 72, 32))
        note.position_in_beats = 0.5
        self.assertEqual([event.pitch for event in self.pattern.notes], [64, 60])
        note.position_in_sixteenth_notes = Fraction(1, 48)
        note.position_in_sixteenth_notes = note.position_in_sixteenth_notes
        note.length_in_beats = 1.5
        note.muted = True
        first, second = self.reopen().tracks[0].patterns[0].notes
        self.assertEqual((first.position_in_ticks, first.length_in_ticks, first.muted), (1, 144, True))
        self.assertEqual(second.position_in_ticks, 48)

    def test_invalid_units_and_track_defaults_leave_no_events(self):
        for arguments in [
            {},
            dict(position_in_ticks=True),
            dict(position_in_beats=0, position_in_ticks=0),
            dict(position_in_beats=0.1),
            dict(position_in_beats=float('nan')),
            dict(position_in_ticks=12, length_in_ticks=-1),
            dict(position_in_ticks=0, length_in_beats=1, length_in_sixteenth_notes=4),
        ]:
            with self.subTest(arguments=arguments), self.assertRaises(DomainError):
                self.pattern.add_note(60, **arguments)
        for key, value in [
            ('new_note_velocity', 128),
            ('new_note_length_in_ticks', 0),
            ('new_note_chance', 101),
        ]:
            previous = self.track.raw[key]
            self.track.raw[key] = value
            with self.assertRaises(DomainError):
                self.pattern.add_note('C4', position_in_beats=0)
            self.track.raw[key] = previous
        self.assertEqual(self.project.to_dict()['files']['notes.dat']['content']['tracks'], [])

    def test_drum_editing_and_lane_lookup(self):
        self.track.set_type("DRUM")
        lane = self.track.get_lane_by_name('KICK')
        lane.name = 'BASS DRUM'
        lane.note = 'C3'
        lane.output_channel = 10
        hit = self.pattern.add_hit(lane='BASS DRUM', position_in_beats=1, velocity=114, transpose=-1)
        hit.velocity = 78
        hit.length_in_sixteenth_notes = 0.5
        hit.chance = 60
        hit.position_in_ticks = 12
        self.pattern.add_hit(lane.index, position_in_ticks=0)
        self.pattern.transpose(2)
        loaded = self.reopen().tracks[0]
        first, second = loaded.patterns[0].hits
        self.assertEqual((second.lane.note, second.transpose, second.lane.output_channel), (36, 1, 10))
        self.assertEqual(
            (second.original_velocity, second.velocity, second.chance, second.length_in_ticks),
            (114, 78, 60, 24),
        )
        self.assertEqual(first.lane.name, 'BASS DRUM')
        self.pattern.remove_hit(hit)
        with self.assertRaises(DomainError):
            self.pattern.remove_hit(hit)
        self.pattern.remove_hit(self.pattern.hits[0])
        self.assertEqual(self.project.to_dict()['files']['drums.dat']['content']['tracks'], [])

    def test_drum_pitch_checks_include_existing_hits(self):
        self.track.set_type('DRUM')
        lane = self.track.drum_lanes[0]
        lane.note = 120
        self.pattern.add_hit(lane, position_in_ticks=0, transpose=7)
        with self.assertRaises(DomainError):
            lane.note = 121
        with self.assertRaises(DomainError):
            self.pattern.add_hit(lane, position_in_ticks=0, transpose=8)
        self.assertEqual(lane.note, 120)
        self.assertEqual(len(self.pattern.hits), 1)

    def test_pattern_transforms_are_stable_and_transpose_is_atomic(self):
        first = self.pattern.add_note(60, position_in_ticks=24)
        second = self.pattern.add_note(127, position_in_ticks=47)
        self.pattern.add_note(70, position_in_ticks=767)
        with self.assertRaises(DomainError):
            self.pattern.transpose(1)
        self.assertEqual(first.pitch, 60)
        self.pattern.quantize(resolution_in_ticks=48)
        self.assertEqual(
            [(note.position_in_ticks, note.pitch) for note in self.pattern.notes], [(0, 70), (48, 60), (48, 127)]
        )
        self.pattern.shift(position_in_ticks=-12)
        self.assertEqual([note.position_in_ticks for note in self.pattern.notes], [36, 36, 756])
        self.pattern.transpose(-12)
        self.assertEqual(second.pitch, 115)
        self.pattern.clear()
        self.assertFalse(self.pattern.notes)

    def test_meter_resizes_only_empty_automatic_patterns(self):
        self.pattern.add_note(60, position_in_ticks=0)
        self.track.patterns[1].length_in_sixteenth_notes = 32
        self.track.add_effect('ARP').lock_parameter(2, 'STYLE', 'UP')
        self.track.add_cc_automation_lane(1).add_point(3, position_in_ticks=0, value=1)
        self.project.time_signature = (7, 8)
        patterns = self.reopen().tracks[0].patterns
        self.assertEqual([pattern.length_in_sixteenth_notes for pattern in patterns[:5]], [16, 32, 16, 16, 14])
        self.assertEqual([pattern.raw['length_set_by_hand'] for pattern in patterns[:5]], [True, True, True, True, False])
        for invalid in [(0, 4), (4, 3), (4, True), (4, 4.0)]:
            with self.assertRaises(DomainError):
                self.project.time_signature = invalid

    def test_edit_expression_and_note_conditions(self):
        self.track.set_type('MPE')
        self.track.new_note_math = 'FIRST'
        self.track.new_note_roll = '1/8'
        note = self.pattern.add_note(60, position_in_beats=1, length_in_beats=1, note_off_velocity=31)
        other = self.pattern.add_note('G5', position_in_ticks=0, infinite=True)
        self.assertEqual((note.math, note.roll), ('FIRST', '1/8'))
        note.roll = '1/16'
        note.math = '! 1:4'
        note.set_expression_curve('pitchbend', [(0, 8192), (192, 16383)])
        note.set_expression_point('pitchbend', 10000, position_in_beats=0.5)
        note.set_expression_point('pitchbend', 9000, position_in_sixteenth_notes=2)
        note.set_expression_point('pressure', 80, position_in_ticks=0)
        note.set_expression_point('timbre', 1, position_in_ticks=12)
        note.remove_expression_point('timbre', 12)
        with self.assertRaises(DomainError):
            note.set_expression_curve('pressure', [(0, 20), (0, 30)])
        note.length_in_ticks = 191
        with self.assertRaises(DomainError):
            note.set_expression_point('pressure', 128, position_in_ticks=0)
        first, second = self.reopen().tracks[0].patterns[0].mpe_notes
        self.assertEqual(second.length_in_ticks, 191)
        self.assertTrue(first.infinite)
        self.assertEqual(first.curves['pitchbend'], [(0, 8192)])
        self.assertEqual(second.curves['pitchbend'], [(0, 8192), (96, 9000), (192, 16383)])
        self.assertEqual(second.curves['pressure'], [(0, 80)])
        self.assertEqual((second.note_off_velocity, second.math, second.roll), (31, '! 1:4', '1/16'))
        self.pattern.remove_note(other)
        self.pattern.remove_note(note)
        self.assertEqual(self.pattern.mpe_notes, ())
        self.track.set_type('AFTR')
        note = self.pattern.add_note(48, position_in_ticks=0)
        note.set_expression_curve('pressure', [(0, 10), (12, 100)])
        with self.assertRaisesRegex(DomainError, 'AFTR.*only the pressure curve.*pitchbend'):
            note.set_expression_point('pitchbend', 1, position_in_ticks=0)
        self.assertEqual(self.reopen().tracks[0].patterns[0].mpe_notes[0].curves['pressure'][-1], (12, 100))

    def test_drum_routing_and_moving_hits(self):
        self.track.set_type('DRUM')
        self.track.live_first_lane = 8
        target = self.track.drum_lanes[2]
        target.input = 'C5'
        target.cv_gate_output = 'CV/G 2'
        hit = self.pattern.add_hit(0, position_in_ticks=0, transpose=1, roll='1/16', math='FILL')
        target.note = 127
        with self.assertRaises(DomainError):
            hit.lane = target
        self.assertEqual(hit.lane.index, 0)
        target.note = 36
        hit.lane = target.name
        saved = self.reopen().tracks[0]
        self.assertEqual(saved.live_first_lane, 8)
        hit = saved.patterns[0].hits[0]
        self.assertEqual((hit.lane.index, hit.lane.input, hit.lane.cv_gate_output), (2, 60, 'CV/G 2'))
        self.assertEqual((hit.roll, hit.math), ('1/16', 'FILL'))

    def test_transform_patterns_and_clear_selected_parts(self):
        self.project.time_signature = (7, 8)
        self.pattern.add_note(60, position_in_ticks=13, velocity=100)
        self.track.add_cc_automation_lane(1).add_point(0, position_in_ticks=0, value=50)
        variation = self.pattern.duplicate_to(1)
        variation.resize(length_in_bars=2)
        self.assertEqual(variation.length_in_sixteenth_notes, 28)
        variation.resize(length_in_beats=7)
        variation.quantize(resolution_in_sixteenth_notes=0.5)
        variation.shift(position_in_beats=-1)
        self.assertEqual(variation.notes[0].position_in_ticks, 600)
        variation.reverse()
        variation.scale_velocities(1.5)
        self.assertEqual((variation.notes[0].position_in_ticks, variation.notes[0].velocity), (24, 127))
        with self.assertRaises(DomainError):
            variation.clear('notes', 'unknown')
        self.assertEqual(len(variation.notes), 1)
        variation.clear('notes')
        saved = self.reopen().tracks[0]
        self.assertEqual(saved.patterns[1].notes, ())
        self.assertEqual(saved.patterns[0].notes[0].velocity, 100)
        self.assertEqual(saved.automation_lanes[0].get_points(1)[0].value, 50)
        with self.assertRaises(DomainError):
            variation.resize(length_in_beats=0.25)

    def test_default_length_follows_current_pattern_limit(self):
        self.track.new_note_length_in_ticks = 768
        note = self.pattern.add_note(60, position_in_ticks=0)
        self.pattern.resize(length_in_sixteenth_notes=4)
        self.assertEqual((note.length_in_ticks, self.track.new_note_length_in_ticks), (768, 192))
        self.track.patterns[1].resize(length_in_sixteenth_notes=1)
        self.track.select_pattern(1)
        self.assertEqual(self.track.new_note_length_in_ticks, 48)
        self.track.select_pattern(2)
        self.track.new_note_length_in_ticks = 500
        self.track.current_pattern.copy_from(self.pattern)
        self.assertEqual(self.track.new_note_length_in_ticks, 192)
        self.reopen()

    def test_musical_loop_and_curve_positions(self):
        self.project.time_signature = (7, 8)
        self.track.set_type('MPE')
        self.pattern.set_loop(start_in_beats=1, end_in_sixteenth_notes=6)
        note = self.pattern.add_note(60, position_in_ticks=0, length_in_beats=1)
        note.set_expression_curve('pressure', [(0, 2), (0.5, 80), (1, 100)], unit='beats')
        note.remove_expression_point('pressure', position_in_sixteenth_notes=1)
        saved = self.reopen().tracks[0].current_pattern
        self.assertEqual((saved.loop_start_in_ticks, saved.loop_end_in_ticks), (96, 288))
        self.assertEqual(saved.mpe_notes[0].curves['pressure'], [(0, 2), (96, 100)])

    def test_restore_automatic_length_and_pattern_mute(self):
        self.pattern.resize(length_in_bars=2)
        self.assertTrue(self.pattern.length_set_by_hand)
        self.pattern.reset_length()
        self.assertFalse(self.pattern.length_set_by_hand)
        self.assertEqual(self.pattern.length_in_sixteenth_notes, 16)
        self.project.time_signature = (7, 8)
        self.track.pattern_muted = True
        self.assertFalse(self.track.muted)
        saved = self.reopen().tracks[0]
        self.assertTrue(saved.pattern_muted)
        self.assertFalse(saved.current_pattern.length_set_by_hand)
        self.assertEqual(saved.current_pattern.length_in_sixteenth_notes, 14)
