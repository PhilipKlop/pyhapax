import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from pyhapax import DomainError, InvalidValueError, Project, codec, get_setting_values


class DeviceRuleTests(unittest.TestCase):
    def setUp(self):
        self.project = Project.create()
        self.track = self.project.tracks[0]

    def test_project_quantize_sets_every_track(self):
        self.project.tracks[4].quantize = '1/32'
        self.project.quantize = '1/16'
        self.assertEqual({track.quantize for track in self.project.tracks}, {'1/16'})

    def test_a_cv_output_keeps_the_channel_for_the_next_port(self):
        self.track.set_midi_output('A', 3)
        self.track.set_cv_output('CV', 2)
        self.assertEqual(self.track.raw['output']['channel'], 3)
        self.track.set_midi_output('B')
        self.assertEqual(self.track.output, {'port': 'B', 'channel': 3})

    def test_a_track_on_a_cv_output_becomes_mpe(self):
        self.track.set_midi_output('A', 3)
        self.track.set_cv_output('GATE', 4)
        self.track.set_type('MPE')
        self.assertEqual((self.track.output, self.track.raw['output']['channel']), ({'GATE': 4}, 1))
        self.assertEqual(self.project.raw['outputs'], [])
        with self.assertRaises(InvalidValueError):
            self.track.set_cv_output('CV', 1)
        self.track.set_type('POLY')
        self.assertEqual(self.track.raw['output']['channel'], 3)

    def test_a_new_section_takes_the_mutes_of_the_patterns(self):
        self.track.pattern_muted = True
        self.project.tracks[1].muted = True
        self.assertEqual(self.project.add_section('VERSE').muted, (True,) + (False,) * 15)

    def test_an_equal_event_replaces_the_first(self):
        pattern = self.track.patterns[0]
        pattern.add_note('C5', position_in_ticks=0, velocity=50)
        pattern.add_note('C5', position_in_ticks=0, velocity=70)
        self.assertEqual([note.velocity for note in pattern.notes], [70])
        drums = self.project.tracks[1]
        drums.set_type('DRUM')
        drums.patterns[0].add_hit(3, position_in_ticks=0, velocity=50)
        drums.patterns[0].add_hit(3, position_in_ticks=0, velocity=70)
        self.assertEqual([hit.velocity for hit in drums.patterns[0].hits], [70])

    def test_a_boolean_is_no_number(self):
        arp = self.track.add_effect('ARP')
        arp.raw['parameters'][1]['index'] = True
        self.track.patterns[0].add_note('C5', position_in_ticks=0).raw['velocity'] = True
        self.assertEqual(
            {issue.path for issue in self.project.validate()},
            {
                'project.dat tracks.0.effects.slots.1.parameters.1.index',
                'notes.dat tracks.0.patterns.0.notes.0.velocity',
            },
        )

    def test_missing_effect_in_every_destination(self):
        arp = self.track.add_effect('ARP')
        self.track.set_assignment(3, 'FX', effect=arp, parameter='RATE')
        self.track.matrix_rows[1].set_destination('FX', effect=arp, parameter='RATE')
        self.track.set_instrument_default('FX', 1, effect=arp, parameter='RATE')
        self.track.add_effect('LFO').set_destination('FX', effect=arp, parameter='RATE')
        arp.add_automation_lane('RATE')
        other = self.project.tracks[1].add_effect('ARP')
        self.assertEqual(other.raw['effect_id'], arp.raw['effect_id'])
        document = self.project.to_dict()
        settings = document['files']['project.dat']['content']
        del settings['tracks'][0]['effects']['slots']['1']
        with self.assertRaisesRegex(InvalidValueError, 'has no such effect'):
            codec.encode_project_files(document)
        loaded = Project.from_dict(document)
        self.assertEqual(
            {issue.path for issue in loaded.validate()},
            {
                'project.dat tracks.0.effects.assign.3.effect_id',
                'project.dat tracks.0.effects.slots.0.rows.1.destination.effect_id',
                'project.dat tracks.0.effects.slots.2.destination.effect_id',
                'project.dat track_lists.0.0.destination.effect_id',
                'autom.dat tracks.0.lanes.0.destination.effect_id',
            },
        )
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / 'BAD FX'
            with self.assertRaisesRegex(InvalidValueError, 'has no such effect'):
                loaded.save(folder)
            self.assertFalse(folder.exists())

    def test_instrument_default_takes_the_effect_of_another_track(self):
        other = self.project.tracks[4]
        lfo = other.add_effect('LFO')
        self.track.add_effect('ARP')
        self.track.set_instrument_default('FX', 18, effect=lfo, parameter='RATE')
        with self.assertRaises(InvalidValueError):
            self.track.set_instrument_default('FX', 19, effect=lfo, parameter='RATE')
        saved = Project.from_dict(self.project.to_dict()).tracks[0].instrument_defaults
        self.assertEqual([(entry['destination']['track'], entry['value']) for entry in saved], [(4, 18)])
        other.remove_effect(lfo, remove_references=True)
        self.assertEqual(self.track.instrument_defaults, [])

    def test_lane_references_use_track_numbers_and_allow_standalone_conversion(self):
        track = self.project.tracks[5]
        arp = track.add_effect('ARP')
        lane = arp.add_automation_lane('RATE')
        arp.move_to(3)
        lane.raw['destination']['project'] = 'B'
        document = self.project.to_dict()
        lane_data = document['files']['autom.dat']['content']['tracks'][0]['lanes'][0]
        self.assertEqual(lane_data['destination']['project'], 'B')
        self.assertEqual(lane_data['destination']['track'], 5)
        lane_data['destination']['track'] = 1
        with self.assertRaisesRegex(InvalidValueError, 'refers to effect 1 but track 2 has no such effect'):
            codec.encode_project_files(document)
        lane_data['destination'].update(track=5, effect_id=7)
        with self.assertRaisesRegex(InvalidValueError, 'refers to effect 7 but track 6 has no such effect'):
            codec.encode_project_files(document)
        warnings = []
        codec.encode_project_file('autom.dat', document['files']['autom.dat'], warnings.append)
        self.assertTrue(any('project.dat is missing' in warning for warning in warnings))

    def test_matrix_sources_and_destinations(self):
        row = self.track.matrix_rows[0]
        row.set_source('CV IN', number=1)
        row.set_destination('CV OUT', number=2)
        self.project.encode_project_files()
        for name, fields in (
            ('CV IN', dict(number=1)),
            ('VOID', dict(number=1)),
            ('POLY AFTERTOUCH', dict(key='C5')),
        ):
            self.assertNotIn(name, get_setting_values('matrix.destination'))
            with self.assertRaisesRegex(InvalidValueError, 'MATRIX'):
                row.set_destination(name, **fields)
            self.assertEqual(row.destination, dict(type='CV OUT', number=2))
        for name in ('CV IN', 'VOID', 'POLY AFTERTOUCH', 1, 7, 4):
            row.raw['destination'] = dict(type=name)
            with self.assertRaisesRegex(InvalidValueError, 'rows.0.destination.type'):
                self.project.encode_project_files()
        row.raw['destination'] = dict(type='FX', byte_4=160, byte_5=1)
        with self.assertRaisesRegex(InvalidValueError, 'refers to effect 5 but track 1 has no such effect'):
            self.project.encode_project_files()

    def test_parameter_order_and_indices(self):
        parameters = self.track.add_effect('ARP').raw['parameters']
        parameters.reverse()
        with self.assertRaisesRegex(InvalidValueError, 'parameters.0.index'):
            self.project.encode_project_files()
        parameters.reverse()
        parameters[0]['name'] = 'OTHER'
        parameters[0]['current'] = 65535
        self.project.encode_project_files()
        parameters[0]['value'] = 30
        with self.assertRaisesRegex(InvalidValueError, 'ARP STYLE'):
            self.project.encode_project_files()

    def test_unsafe_effect_values_and_pattern_locks(self):
        for effect_type, name, invalid in (
            ('ARP', 'STYLE', 30),
            ('ARP', 'RATE', 11),
            ('ARP', 'RE-TRIG', 14),
            ('CHANCE', 'LOT', 6),
            ('CHANCE', 'SYNC', 6),
            ('ECHO', 'RATE', 44),
            ('ENV', 'SIDECHAIN', 129),
            ('EUCLID', 'RATE', 11),
            ('LFO', 'RATE', 19),
            ('LFO', 'WAVEFOR', 6),
            ('OUTPUT', 'CHANNEL', 16),
            ('REGISTER', 'RATE', 12),
            ('SCALER', 'KEY', 12),
            ('SCALER', 'SCALE', 67),
            ('SWING', 'SYNC', 9),
        ):
            with self.subTest(effect=effect_type, name=name):
                effect = self.track.add_effect(effect_type)
                parameter = next(item for item in effect.raw['parameters'] if item['name'] == name)
                highest = effect.get_parameter_values(name)[-1]
                effect.set_parameter(name, highest)
                effect.lock_parameter(1, name, highest)
                self.assertEqual(self.project.validate(), ())
                for operation in (
                    lambda: effect.set_parameter(name, invalid),
                    lambda: effect.lock_parameter(1, name, invalid),
                ):
                    with self.assertRaises(InvalidValueError):
                        operation()
                parameter['value'] = invalid
                with self.assertRaisesRegex(InvalidValueError, 'parameters.*value'):
                    self.project.encode_project_files()
                parameter['value'] = highest
                parameter['pattern_locks']['1'] = invalid
                with self.assertRaisesRegex(InvalidValueError, 'pattern_locks.1'):
                    self.project.encode_project_files()
                self.track.remove_effect(effect)

    def test_flat_waveform(self):
        effect = self.track.add_effect('LFO')
        effect.set_parameter('WAVEFOR', 'FLAT')
        effect.lock_parameter(1, 'WAVEFOR', 5)
        self.assertEqual(effect.format_parameter_value('WAVEFOR', 5), 'FLAT')
        self.assertEqual(effect.get_parameter('WAVEFOR'), 5)
        self.project.encode_project_files()

    def test_project_waveforms_and_track_quantize(self):
        for settings, field, code in (
            (self.project.raw['lfo_a'], 'waveform', 6),
            (self.project.raw['lfo_b'], 'waveform', 6),
            (self.track.raw['effects'], 'quantize', 5),
        ):
            original = settings[field]
            for value in (code, 255, {'stored': code}):
                settings[field] = value
                with self.assertRaisesRegex(InvalidValueError, field):
                    self.project.encode_project_files()
            settings[field] = original

    def test_section_references_are_numbered_patterns(self):
        section = self.project.add_section('INTRO')
        section.select_pattern(1, 15)
        self.project.encode_project_files()
        for index in (16, 17, 127):
            section.raw['patterns'][1] = index
            with self.assertRaisesRegex(InvalidValueError, 'sections.0.patterns.1'):
                self.project.encode_project_files()
            with self.assertRaises(InvalidValueError):
                _ = section.patterns
        self.track.raw['current_pattern'] = 16
        with self.assertRaisesRegex(InvalidValueError, 'SNAPSHOT'):
            self.project.add_section('SECOND')
        self.assertEqual(len(self.project.sections), 1)

    def test_loop_endpoints(self):
        pattern = self.track.current_pattern
        for start, end in ((0, None), (48, 96), (0, 384)):
            pattern.set_loop(start, end)
            self.project.encode_project_files()
        for start, end in ((383, None), (383, 0), (0, 0), (96, 96), (383, 384), (192, 96), (0, 12)):
            pattern.set_loop(0, 48)
            with self.assertRaises(InvalidValueError):
                pattern.set_loop(start, end)
            self.assertEqual((pattern.loop_start_in_ticks, pattern.loop_end_in_ticks), (0, 48))
            pattern.raw.update(loop_start_in_ticks=start, loop_end_in_ticks=end)
            with self.assertRaisesRegex(InvalidValueError, 'loop_(start|end)_in_ticks'):
                self.project.encode_project_files()

    def test_release_velocity(self):
        for index, track_type in enumerate(('POLY', 'MPE', 'AFTR')):
            track = self.project.tracks[index]
            track.set_type(track_type)
            note = track.current_pattern.add_note(60, position_in_ticks=0, note_off_velocity=127)
            self.project.encode_project_files()
            for value in (128, 200, 255):
                note.raw['note_off_velocity'] = value
                with self.assertRaisesRegex(InvalidValueError, 'note_off_velocity'):
                    self.project.encode_project_files()
            note.raw['note_off_velocity'] = 127

    def test_edit_and_encode_track_values(self):
        for field, valid, invalid in (
            ('new_note_length_in_ticks', 65535, 0),
            ('new_note_velocity', 127, 128),
            ('live_velocity', 127, 128),
            ('live_pressure', 127, 128),
            ('live_timbre', 127, 128),
            ('new_note_utime_in_ticks', -24, -32768),
            ('step_page', 100, 8191),
            ('elasticity', 0.5, 0),
        ):
            with self.subTest(field=field):
                setattr(self.track, field, valid)
                document = self.project.to_dict()
                self.assertEqual(self.project.encode_project_files(), codec.encode_project_files(document))
                with self.assertRaises(InvalidValueError):
                    setattr(self.track, field, invalid)
                self.assertEqual(getattr(self.track, field), valid)
                document['files']['project.dat']['content']['tracks'][0][field] = invalid
                with self.assertRaisesRegex(InvalidValueError, field):
                    codec.encode_project_files(document)
                loaded = Project.from_dict(document)
                self.assertTrue(loaded.validate())
                setattr(loaded.tracks[0], field, valid)
                self.assertEqual(loaded.validate(), ())

    def test_cross_track_automation_uses_target_effect(self):
        local = self.track.add_effect('LFO')
        target = self.project.tracks[1]
        arp = target.add_effect('ARP')
        lane = self.track.add_automation_lane('FX', effect=arp, parameter='RATE')
        self.assertEqual(lane.name, 'ARP RATE')
        self.assertEqual(lane.raw['destination']['track'], 1)
        self.assertEqual(lane.raw['destination']['project'], 'A')
        point = lane.add_point(0, position_in_ticks=0, value='1/16')
        self.assertEqual(point.value, 7)
        with self.assertRaises(InvalidValueError):
            point.value = 65536
        lane.raw['destination']['project'] = 'B'
        document = self.project.to_dict()
        self.assertEqual(
            Project.from_dict(document).encode_project_files(), codec.encode_project_files(document)
        )
        with self.assertRaises(DomainError):
            self.track.add_automation_lane('FX', effect=arp, parameter='RATE')
        with self.assertRaises(DomainError):
            target.copy_from(self.track)
        self.track.remove_effect(local)
        copy = lane.copy_to(self.project.tracks[2])
        self.assertEqual(copy.raw['destination']['track'], 1)
        with self.assertRaises(DomainError):
            target.remove_effect(arp)
        target.remove_effect(arp, remove_references=True)
        self.assertFalse(self.track.automation_lanes)
        self.assertFalse(self.project.tracks[2].automation_lanes)
        self.assertEqual(self.project.validate(), ())

    def test_cross_track_retargeting_is_atomic(self):
        lane = self.track.add_cc_automation_lane(74)
        point = lane.add_point(0, position_in_ticks=0, value=127)
        arp = self.project.tracks[1].add_effect('ARP')
        lane.default = 70
        other = Project.create().tracks[1].add_effect('ARP')
        with self.assertRaises(InvalidValueError):
            lane.set_destination('FX', effect=other, parameter='RATE')
        self.assertEqual(lane.name, 'CC 74')
        lane.default = None
        lane.set_destination('FX', effect=arp, parameter='RATE')
        self.assertEqual(lane.name, 'ARP RATE')
        self.assertEqual(point.value, 127)
        point.raw['value'] = 65536
        with self.assertRaisesRegex(InvalidValueError, 'points.0.value'):
            self.project.encode_project_files()

    def test_stored_track_for_modulation_and_assignments(self):
        arp = self.track.add_effect('ARP')
        self.track.matrix_rows[0].set_destination('FX', effect=arp, parameter='RATE')
        routes = [self.track.matrix_rows[0].raw]
        for name in ('ENV', 'LFO'):
            effect = self.track.add_effect(name)
            effect.set_destination('FX', effect=arp, parameter='RATE')
            routes.append(effect.raw)
        for route in routes:
            route['destination'].update(track=1, project='B')
        saved = self.project.to_dict()
        self.assertEqual(Project.from_dict(saved).to_dict(), saved)
        self.track.set_assignment(0, 'FX', effect=arp, parameter='RATE')
        self.track.raw['effects']['assign']['0']['track'] = 1
        with self.assertRaisesRegex(InvalidValueError, 'assign.0.track'):
            self.project.encode_project_files()
        self.project.tracks[1].add_effect('ARP')
        warnings = []
        self.project.encode_project_files(warnings.append)
        self.assertTrue(any('track must be 0, got 1' in text for text in warnings))

    def test_automation_ranges_in_both_interfaces(self):
        for target, fields, maximum in (
            ('CC', dict(number=74), 127),
            ('AFTERTOUCH', {}, 127),
            ('PC', {}, 127),
            ('NRPN', dict(msb=1, lsb=2, bits=7), 127),
            ('NRPN', dict(msb=1, lsb=2, bits=14), 16383),
            ('PITCHBEND', {}, 16383),
            ('CC PAIR', dict(first_number=4, second_number=36), 16383),
        ):
            with self.subTest(target=target, fields=fields):
                lane = self.track.add_automation_lane(target, **fields)
                point = lane.add_point(0, position_in_ticks=0, value=maximum)
                self.assertEqual(self.project.validate(), ())
                with self.assertRaises(InvalidValueError):
                    point.value = maximum + 1
                self.assertEqual(point.value, maximum)
                document = self.project.to_dict()
                data = document['files']['autom.dat']['content']['tracks'][0]['lanes'][0]
                data['patterns'][0]['points'][0]['value'] = maximum + 1
                with self.assertRaisesRegex(InvalidValueError, 'points.0.value'):
                    codec.encode_project_files(document)
                lane.raw.update(default=maximum + 1, row_values=[maximum + 1] * 8)
                self.assertEqual(len(self.project.validate()), 9)
                self.track.remove_automation_lane(lane)

    def test_velocity_automation_preserves_the_value_and_reports_clamping(self):
        lane = self.track.add_automation_lane('VELOCITY')
        lane.add_point(0, position_in_ticks=0, value=128)
        document = self.project.to_dict()
        warnings = []
        expected = codec.encode_project_files(document, warnings.append)
        self.assertEqual(len(warnings), 1)
        self.assertTrue(any('exceeds the maximum of 127' in text for text in warnings))
        actual = []
        self.assertEqual(self.project.encode_project_files(actual.append), expected)
        self.assertEqual(warnings, actual)

    def test_expression_ranges(self):
        self.track.set_type('MPE')
        note = self.track.current_pattern.add_note('C4', position_in_ticks=0)
        for curve, maximum in (('pitchbend', 16383), ('pressure', 127), ('timbre', 127)):
            note.set_expression_point(curve, maximum, position_in_ticks=0)
            with self.assertRaises(InvalidValueError):
                note.set_expression_point(curve, maximum + 1, position_in_ticks=0)
            point = note.raw['curves'][curve]['points'][0]
            point['value'] = maximum + 1
            with self.assertRaisesRegex(InvalidValueError, curve):
                self.project.encode_project_files()
            point['value'] = maximum

    def test_channel_label_and_stored_value_are_distinct(self):
        output = self.track.add_effect('OUTPUT')
        self.assertEqual(output.parse_parameter_value('CHANNEL', '16'), 15)
        with self.assertRaises(InvalidValueError):
            output.set_parameter('CHANNEL', 16)

    def test_elasticity_preserves_the_stored_percentage(self):
        self.track.elasticity = 655.35
        warnings = []
        self.project.encode_project_files(warnings.append)
        self.assertTrue(any('exceeds the maximum of 200%' in message for message in warnings), warnings)
        self.assertEqual(self.track.elasticity, 655.35)

    def test_snapshot_and_hidden_event(self):
        pattern = self.track.current_pattern
        note = pattern.add_note('C4', position_in_ticks=65535)
        self.track.select_snapshot()
        self.assertEqual(self.track.raw['current_pattern'], 16)
        with self.assertRaises(InvalidValueError):
            _ = self.track.current_pattern
        self.project.encode_project_files()
        self.track.select_pattern(0)
        self.assertEqual(note.position_in_ticks, 65535)

    def test_stored_codes_follow_the_same_playback_rules(self):
        self.track.held_notes = [(1, 'C5', 90)]
        self.track.current_pattern.add_note('C4', position_in_ticks=0)
        document = self.project.to_dict()
        track = document['files']['project.dat']['content']['tracks'][0]
        pattern = track['patterns'][0]
        note = document['files']['notes.dat']['content']['tracks'][0]['patterns'][0]['notes'][0]
        for record, field, invalid in (
            (pattern, 'loop_end_in_ticks', 97),
            (track, 'live_key', 255),
            (track['held_notes'][0], 'pitch', 200),
            (note, 'pitch', 200),
            (track['input'], 'channel', 99),
        ):
            original = record[field]
            for value in (invalid, {'stored': invalid}):
                with self.subTest(field=field, value=value):
                    record[field] = value
                    with self.assertRaisesRegex(InvalidValueError, field):
                        codec.encode_project_files(document)
            record[field] = original
        pattern['loop_start_in_ticks'] = 48
        pattern['loop_end_in_ticks'] = {'stored': 48}
        with self.assertRaisesRegex(InvalidValueError, 'loop_end_in_ticks'):
            codec.encode_project_files(document)
        pattern['loop_end_in_ticks'] = {'stored': 65535}
        for code, channel in ((0, 1), (15, 16), (16, 'ALL')):
            track['input']['channel'] = {'stored': code}
            binary = codec.encode_project_files(document)['project.dat']
            saved = codec.decode_project_file('project.dat', binary)['content']['tracks'][0]
            self.assertEqual(saved['input']['channel'], channel)
            self.assertIsNone(saved['patterns'][0]['loop_end_in_ticks'])

    def test_extending_a_pattern_can_expose_an_off_grid_loop_end(self):
        pattern = self.track.current_pattern
        pattern.length_in_sixteenth_notes = 8
        pattern.raw['loop_end_in_ticks'] = 385
        self.project.encode_project_files()
        pattern.length_in_sixteenth_notes = 16
        with self.assertRaisesRegex(InvalidValueError, 'loop_end_in_ticks'):
            self.project.encode_project_files()
        pattern.set_loop(0, 384)
        self.assertEqual(self.project.validate(), ())

    def test_shortening_preserves_the_loop_end_while_the_start_is_in_range(self):
        pattern = self.track.current_pattern
        pattern.set_loop(48, 768)
        pattern.length_in_sixteenth_notes = 8
        warnings = []
        encoded = self.project.encode_project_files(warnings.append)
        self.assertEqual(len(warnings), 1)
        self.assertIn('exceeds the pattern length of 384 ticks', warnings[0])
        saved = codec.decode_project_file('project.dat', encoded['project.dat'])
        self.assertEqual(saved['content']['tracks'][0]['patterns'][0]['loop_end_in_ticks'], 768)
        pattern.length_in_sixteenth_notes = 1
        self.assertEqual((pattern.loop_start_in_ticks, pattern.loop_end_in_ticks), (0, None))

    def test_active_controls_warn_once_for_each_value_outside_the_panel_range(self):
        row = self.track.matrix_rows[0]
        row.set_source('CC', number=1)
        row.set_destination('CC', number=4)
        self.track.quantize = '1/16'
        self.project.lfo_a.sync = False
        self.project.lfo_b.waveform = 'FLAT'
        settings = (
            (row, 'depth', 200),
            (row, 'offset', 100),
            (self.track, 'quantize_strength', 100),
            (self.project.lfo_a, 'free_rate', 100),
            (self.project.lfo_b, 'level', 100),
        )
        warnings = []
        for setting_owner, field, maximum in settings:
            setattr(setting_owner, field, maximum)
        self.project.encode_project_files(warnings.append)
        self.assertEqual(warnings, [])
        for setting_owner, field, maximum in settings:
            setattr(setting_owner, field, maximum + 1)
        self.project.encode_project_files(warnings.append)
        self.assertEqual(len(warnings), len(settings))
        for _, field, _ in settings:
            self.assertTrue(any(field in message for message in warnings), field)

    def test_cv_gate_rejects_unsafe_codes_before_assignment(self):
        lane = self.track.drum_lanes[0]
        lane.cv_gate_output = 'GATE 1'
        with self.assertRaises(InvalidValueError):
            lane.cv_gate_output = 256
        self.assertEqual(lane.cv_gate_output, 'GATE 1')

    def test_env_accepts_both_pitch_spellings(self):
        effect = self.track.add_effect('ENV')
        for label, code in (('C5', 61), ('C 5', 61), ('ALL', 0)):
            self.assertEqual(effect.parse_parameter_value('SIDECHAIN', label), code)

    def test_full_pattern_note_length(self):
        pattern = self.track.current_pattern
        pattern.length_in_sixteenth_notes = 512
        note = pattern.add_note('C4', position_in_ticks=0, length_in_ticks=24576)
        warnings = []
        self.project.encode_project_files(warnings.append)
        self.assertEqual(warnings, [])
        with self.assertRaises(InvalidValueError):
            note.length_in_ticks = 65536

    def test_effect_automation_points_are_stored_within_the_panel_range(self):
        for effect_name, limits in (
            ('ARP', {'STYLE': 29, 'RATE': 10, 'GATE': 200}),
            ('CHANCE', {'LOT': 5}),
            ('LFO', {'WAVEFOR': 4, 'RATE': 18}),
            ('OUTPUT', {'OUTPUT': 10, 'CHANNEL': 15, 'CABLE': 15}),
        ):
            for parameter, maximum in limits.items():
                project = Project.create()
                lane = project.tracks[0].add_effect(effect_name).add_automation_lane(parameter)
                point = lane.add_point(0, position_in_ticks=0, value=maximum)
                warnings = []
                expected = project.encode_project_files(warnings.append)
                self.assertEqual(warnings, [])
                for value in (maximum + 1, 65535):
                    with self.subTest(effect=effect_name, parameter=parameter, value=value):
                        point.value = value
                        warnings.clear()
                        self.assertEqual(project.encode_project_files(warnings.append), expected)
                        self.assertEqual(warnings, [
                            f'autom.dat tracks.0.lanes.0.patterns.0.points.0.value: {effect_name} {parameter} {value} '
                            f'exceeds the maximum of {maximum} and has been converted to {maximum}'
                        ])
                        self.assertEqual(point.value, value)
                        self.assertEqual(project.validate(), ())

    def test_imported_automation_points_are_stored_within_the_panel_range(self):
        lane = self.track.add_effect('ARP').add_automation_lane('RATE')
        lane.add_point(0, position_in_ticks=0, value=10)
        expected = self.project.encode_project_files()
        document = self.project.to_dict()
        stored = document['files']['autom.dat']['content']['tracks'][0]['lanes'][0]
        stored['patterns'][0]['points'][0]['value'] = 127
        imported = Project.from_dict(document)
        for encode in (lambda report: codec.encode_project_files(document, report), imported.encode_project_files):
            warnings = []
            self.assertEqual(encode(warnings.append), expected)
            self.assertEqual(len(warnings), 1)
            self.assertIn('ARP RATE 127 exceeds the maximum of 10 and has been converted to 10', warnings[0])
        self.assertEqual(stored['patterns'][0]['points'][0]['value'], 127)
        self.assertEqual(imported.to_dict(), self.project.to_dict())

    def test_effect_lane_defaults_and_rows_keep_stored_values(self):
        lane = self.track.add_effect('CHANCE').add_automation_lane('LOT')
        lane.default = 65535
        lane.row_values = range(8)
        warnings = []
        encoded = self.project.encode_project_files(warnings.append)
        self.assertEqual(len(warnings), 3, warnings)
        self.assertTrue(all('is outside the range' in message for message in warnings))
        document = self.project.to_dict()
        stored = document['files']['autom.dat']['content']['tracks'][0]['lanes'][0]
        self.assertEqual(stored['default'], 65535)
        self.assertEqual(stored['row_values'], list(range(8)))
        actual = []
        self.assertEqual(codec.encode_project_files(document, actual.append), encoded)
        self.assertEqual(actual, warnings)

    def test_midi_import_lengths(self):
        for index, name in enumerate(('POLY', 'DRUM', 'MPE', 'AFTR')):
            track = self.project.tracks[index]
            track.set_type(name)
            track.new_note_length_in_ticks = 65535
            pattern = track.current_pattern
            event = (pattern.add_hit if name == 'DRUM' else pattern.add_note)(0, position_in_ticks=0)
            self.assertEqual(event.length_in_ticks, 65535)
            warnings = []
            self.project.encode_project_files(warnings.append)
            maximum = ': 65535 exceeds the maximum of 24576 ticks'
            self.assertTrue(any(maximum in warning for warning in warnings), warnings)
            if index < 2:
                event.length_in_ticks = 0
                warnings.clear()
                self.project.encode_project_files(warnings.append)
                self.assertTrue(any(': 0 is below the minimum of 1 tick' in warning for warning in warnings))
            else:
                with self.assertRaises(InvalidValueError):
                    event.length_in_ticks = 0
                with self.assertRaises(InvalidValueError):
                    pattern.add_note(60, position_in_ticks=12, length_in_ticks=0)
                event.raw['length_in_ticks'] = 0
                warnings.clear()
                self.assertTrue(self.project.validate(warnings.append))
                self.assertTrue(any(': 0 is below the minimum of 1 tick' in warning for warning in warnings))
                with self.assertRaisesRegex(InvalidValueError, 'length_in_ticks'):
                    self.project.encode_project_files()
                event.length_in_ticks = 1

    def test_modulation_can_target_the_same_effect(self):
        for name, parameter in [('LFO', 'RATE'), ('ENV', 'ATTACK')]:
            effect = self.track.add_effect(name)
            effect.set_destination('FX', effect=effect, parameter=parameter)
            self.assertEqual(effect.destination['effect_id'], effect.raw['effect_id'])
        self.assertEqual(self.project.validate(), ())

    def test_repeated_values_produce_warnings_without_changing_the_document(self):
        self.project.add_section('INTRO')
        self.track.set_instrument_default('CC', 50, number=74)
        lane = self.track.add_cc_automation_lane(74)
        lane.add_point(0, position_in_ticks=48, value=32)
        self.track.set_type('MPE')
        note = self.track.current_pattern.add_note(60, position_in_ticks=0)
        note.set_expression_curve('pressure', [(0, 40)])
        document = self.project.to_dict()
        settings = document['files']['project.dat']['content']
        lanes = document['files']['autom.dat']['content']['tracks'][0]['lanes']
        pattern = document['files']['mpe.dat']['content']['tracks'][0]['patterns'][0]
        for records in (
            settings['sections'],
            settings['track_lists'][0],
            lanes,
            lanes[0]['patterns'][0]['points'],
            pattern['notes'][0]['curves']['pressure']['points'],
        ):
            records.append(deepcopy(records[0]))
        before = deepcopy(document)
        warnings = []
        encoded = codec.encode_project_files(document, warnings.append)
        self.assertEqual(len(warnings), 5, warnings)
        self.assertEqual(before, document)
        self.assertEqual(encoded, Project.from_dict(document).encode_project_files())
