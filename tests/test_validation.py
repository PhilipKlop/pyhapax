import json
import subprocess
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from pyhapax import (
    CapacityError,
    CodecError,
    DomainError,
    HapaxError,
    InvalidValueError,
    Project,
    codec,
)


class ValidationTests(unittest.TestCase):
    def test_missing_row_range_names_the_lane_and_the_destination(self):
        project = Project()
        project.tracks[0].add_effect('ARP')
        location = {'file': 'autom.dat', 'path': ['tracks', 0, 'lanes', 0], 'numbers': {'track': 1, 'lane': 1}}
        for destination, reason in (
            ({'type': 'FX', 'effect_id': 5, 'track': 0, 'parameter_index': 1}, 'track 1 has no effect 5'),
            ({'type': 'FX', 'effect_id': 1, 'track': 0, 'parameter_index': 200}, 'effect 1 on track 1 has no parameter 200'),
            ({'type': 12}, 'destination type 12 is unknown'),
        ):
            with self.subTest(destination=destination), self.assertRaises(CodecError) as raised:
                codec.hapaxformat.get_absent_value(
                    codec.FORMAT_DEFINITION, 'lane', ['row_values'],
                    {'destination': destination, 'track': project.tracks[0].raw, 'location': location},
                )
            self.assertEqual(
                str(raised.exception),
                f'autom.dat tracks.0.lanes.0.row_values (track 1, lane 1): {reason}. Choose a different destination',
            )

    def setUp(self):
        self.project = Project.create()
        self.track = self.project.tracks[0]
        self.pattern = self.track.current_pattern

    def test_error_hierarchy(self):
        for error in (CodecError, DomainError):
            self.assertTrue(issubclass(error, HapaxError))
        self.assertTrue(issubclass(codec.FormatError, CodecError))
        self.assertTrue(issubclass(InvalidValueError, DomainError))
        self.assertTrue(issubclass(CapacityError, DomainError))

    def test_transposition_errors_distinguish_the_interval_from_the_resulting_pitch(self):
        note = self.pattern.add_note(126, position_in_ticks=0)
        with self.assertRaisesRegex(InvalidValueError, 'Transposition.*-127 and 127 semitones.*128'):
            self.pattern.transpose(128)
        with self.assertRaisesRegex(InvalidValueError, r'MIDI note 126.*\+2 semitones.*128.*0 to 127'):
            self.pattern.transpose(2)
        self.assertEqual(note.pitch, 126)

    def test_edit_errors_identify_units_and_choices(self):
        with self.assertRaisesRegex(InvalidValueError, 'Loop end.*97.*48 ticks'):
            self.pattern.set_loop(end_in_ticks=97)
        with self.assertRaisesRegex(InvalidValueError, r'Elasticity.*0\.01%.*655\.35%.*Got 0'):
            self.track.elasticity = 0
        with self.assertRaisesRegex(InvalidValueError, 'MIN DORAN.*MIN DORIAN'):
            self.project.scale = 'MIN DORAN'
        with self.assertRaisesRegex(InvalidValueError, 'MIDI input.*C.*A, B, USB DEVICE, USB HOST'):
            self.track.set_midi_input('C')
        with self.assertRaisesRegex(InvalidValueError, 'Live jump in semitones.*20.*8, 12, 16'):
            self.track.live_jump = 20
        with self.assertRaisesRegex(InvalidValueError, 'muted.*True, False.*yes'):
            self.track.muted = 'yes'

    def test_format_errors_display_the_same_message_as_the_cli(self):
        with self.assertRaises(codec.FormatError) as failure:
            codec.encode_project_files({'format': 'other'})
        self.assertEqual(str(failure.exception), codec.format_error(failure.exception))
        self.assertIn('"hapaxOS project"', str(failure.exception))
        self.assertIn('"other"', str(failure.exception))

    def test_invalid_document_structure(self):
        document = self.project.to_dict()
        for content in (None, {}, {'versions': {}}, {'versions': [], 'content': {}}):
            malformed = dict(document, files={'project.dat': content})
            for operation in (
                Project.from_dict,
                codec.upgrade_and_normalize_project,
                codec.encode_project_files,
            ):
                with self.subTest(operation=operation, content=content), self.assertRaises(codec.FormatError):
                    operation(malformed)

    def test_validation_reports_independent_problems_without_changes(self):
        self.assertEqual(self.project.validate(), ())
        self.track.raw['name'] = 'A\0B'
        self.track.raw['number'] = 7
        self.pattern.add_note(60, position_in_ticks=0).raw['velocity'] = 200
        before = deepcopy((self.project.raw, self.pattern.notes[0].raw))
        issues = self.project.validate()
        self.assertEqual((self.project.raw, self.pattern.notes[0].raw), before)
        self.assertEqual(
            {issue.path for issue in issues},
            {
                'project.dat tracks.0.number',
                'project.dat tracks.0.name',
                'notes.dat tracks.0.patterns.0.notes.0.velocity',
            },
        )
        self.assertTrue(all(issue.message for issue in issues))

    def test_validation_and_encoding_report_the_same_failures(self):
        note = self.pattern.add_note(60, position_in_ticks=0)
        note.raw['velocity'] = 200
        self.track.raw['name'] = 'A\0B'
        for field in ('velocity', 'name'):
            issue = self.project.validate()[0]
            self.assertTrue(issue.path.endswith(field))
            for operation in (self.project.encode_project_files, self.project.to_dict):
                with self.assertRaises(InvalidValueError) as failure:
                    operation()
                self.assertIn(issue.path, str(failure.exception))
                self.assertIn(issue.message, str(failure.exception))
            note.raw['velocity'] = 80
        self.track.name = 'BASS'
        pool = codec.FORMAT_DEFINITION['files']['memory_pools']['notes_and_hits']
        with patch.dict(pool, max_elements=1):
            issue, = self.project.validate()
            with self.assertRaises(CapacityError) as failure:
                self.project.encode_project_files()
            self.assertEqual(str(failure.exception), str(issue))
        self.assertEqual(self.project.validate(), ())

    def test_round_trip_checks_the_hit_against_the_lane_in_another_file(self):
        self.track.set_type('DRUM')
        self.track.drum_lanes[0].note = 36
        self.pattern.add_hit(0, position_in_ticks=0)
        files = self.project.to_dict()['files']
        hit = files['drums.dat']['content']['tracks'][0]['patterns'][0]['hits'][0]
        hit['transpose'] = -37
        with tempfile.TemporaryDirectory() as directory:
            for name in ('project.dat', 'drums.dat'):
                entry = files[name]
                path = Path(directory) / name
                path.write_bytes(codec.encode_project_file(name, entry))
                self.assertTrue(codec.does_file_round_trip_exactly(path))
            result = subprocess.run(
                ['hapax2json', 'verify-roundtrip', directory], capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn('transpose', result.stderr)
            self.assertNotIn('Traceback', result.stderr)

    def assert_capacity_failure(self, pool, limit, *operations):
        before = self.project.to_dict()
        pools = codec.FORMAT_DEFINITION['files']['memory_pools']
        with patch.dict(pools[pool], max_elements=limit + 1):
            for operation in operations:
                with self.subTest(operation=operation):
                    with self.assertRaisesRegex(CapacityError, pool):
                        operation()
                    self.assertEqual(self.project.to_dict(), before)

    def test_note_and_hit_capacity_before_edits_and_copies(self):
        self.pattern.add_note(60, position_in_ticks=0)
        other = self.project.tracks[1]
        other.set_type('DRUM')
        self.assert_capacity_failure(
            'notes_and_hits',
            1,
            lambda: self.pattern.add_note(62, position_in_ticks=0),
            lambda: other.current_pattern.add_hit(0, position_in_ticks=0),
            lambda: self.pattern.select_events().copy_to(self.track.patterns[1]),
            lambda: self.track.patterns[1].copy_from(self.pattern),
            lambda: self.project.tracks[2].copy_from(self.track),
            lambda: self.project.copy_pattern_row(0, 1),
        )

    def test_row_copy_accounts_for_replaced_events_across_tracks(self):
        self.pattern.add_note(60, position_in_ticks=0)
        other = self.project.tracks[1]
        other.patterns[1].add_note(62, position_in_ticks=0)
        pools = codec.FORMAT_DEFINITION['files']['memory_pools']
        with patch.dict(pools['notes_and_hits'], max_elements=3):
            self.project.copy_pattern_row(0, 1)
            self.assertFalse(other.patterns[1].notes)
            self.assertEqual(self.track.patterns[1].notes[0].pitch, 60)
            self.assertEqual(self.project.validate(), ())

    def test_expression_capacity_before_changes(self):
        self.track.set_type('MPE')
        note = self.pattern.add_note(60, position_in_ticks=0)
        self.assert_capacity_failure('mpe_notes', 1, lambda: self.pattern.add_note(60, position_in_ticks=1))
        self.assert_capacity_failure(
            'curve_points',
            3,
            lambda: self.pattern.add_note(60, position_in_ticks=1),
            lambda: note.set_expression_point('pressure', 20, position_in_ticks=1),
            lambda: note.set_expression_curve('pressure', [(0, 10), (1, 20)]),
        )

    def test_automation_capacity_before_changes(self):
        lane = self.track.add_cc_automation_lane(74)
        lane.add_point(0, position_in_ticks=0, value=60)
        self.assert_capacity_failure(
            'automation_points',
            1,
            lambda: lane.add_point(0, position_in_ticks=1, value=30),
            lambda: lane.copy_points(0, 1),
            lambda: lane.copy_to(self.project.tracks[1]),
            lambda: self.track.patterns[1].copy_from(self.pattern),
        )

    def test_partial_upgrades_keep_only_supplied_files(self):
        document = self.project.to_dict()
        for name, entry in document['files'].items():
            with self.subTest(name=name):
                partial = dict(document, files={name: entry})
                upgraded = codec.upgrade_and_normalize_project(partial)
                self.assertEqual(list(upgraded['files']), [name])
                self.assertEqual(codec.encode_project_files(partial), codec.encode_project_files(upgraded))

    def test_invalid_inherited_defaults_leave_the_pattern_empty(self):
        document = self.project.to_dict()
        track = document['files']['project.dat']['content']['tracks'][0]
        for field, argument, value in (
            ('new_note_chance', 'chance', 101),
            ('new_note_velocity', 'velocity', 128),
        ):
            with self.subTest(field=field):
                previous = track[field]
                track[field] = value
                pattern = Project.from_dict(document).tracks[0].current_pattern
                for arguments in ({}, {argument: value}):
                    with self.assertRaises(InvalidValueError):
                        pattern.add_note('C4', position_in_ticks=12, **arguments)
                self.assertFalse(pattern.notes)
                track[field] = previous

    def test_snapshot_selection_survives_conversion_and_save(self):
        self.track.add_cc_automation_lane(74).raw['patterns'][16]['points'] = [
            dict(position_in_ticks=0, value=125)
        ]
        document = self.project.to_dict()
        track = document['files']['project.dat']['content']['tracks'][0]
        track['current_pattern'] = 16
        warnings = []
        encoded = codec.encode_project_files(document, warnings.append)
        self.assertTrue(any('tracks.0.current_pattern' in text and 'SNAPSHOT' in text for text in warnings))
        project = Project.from_dict(document)
        self.assertEqual(project.encode_project_files(), encoded)
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / 'SNAP TEST'
            project.save(folder)
            loaded = Project.open(folder)
        saved = loaded.to_dict()['files']
        self.assertEqual(saved['project.dat']['content']['tracks'][0]['current_pattern'], 16)
        lane = saved['autom.dat']['content']['tracks'][0]['lanes'][0]
        self.assertEqual(lane['patterns'][16]['points'][0]['value'], 125)
        with self.assertRaisesRegex(InvalidValueError, 'track 1 is SNAPSHOT'):
            _ = loaded.tracks[0].current_pattern
        with self.assertRaises(InvalidValueError):
            loaded.tracks[0].select_pattern(16)
        loaded.tracks[0].select_pattern(15)
        self.assertEqual(loaded.tracks[0].current_pattern.number, 16)
        track['current_pattern'] = 17
        with self.assertRaisesRegex(InvalidValueError, 'current_pattern'):
            codec.encode_project_files(document)

    def test_invalid_references_can_be_inspected_and_repaired(self):
        self.track.set_type('DRUM')
        self.pattern.add_hit(0, position_in_ticks=0)
        document = self.project.to_dict()
        document['files']['project.dat']['content']['tracks'][0]['current_pattern'] = 16
        document['files']['drums.dat']['content']['tracks'][0]['patterns'][0]['hits'][0]['lane'] = 16
        loaded = Project.from_dict(document)
        track = loaded.tracks[0]
        with self.assertRaises(InvalidValueError):
            _ = track.current_pattern
        track.select_pattern(0)
        hit = track.current_pattern.hits[0]
        for read_lane_reference in (lambda: hit.lane, lambda: hit.lane.note, lambda: repr(hit)):
            with self.assertRaises(InvalidValueError):
                read_lane_reference()
        with self.assertRaisesRegex(InvalidValueError, 'lane'):
            loaded.encode_project_files()
        hit.lane = 15
        loaded.encode_project_files()

    def test_zero_bytes_in_text(self):
        self.project.add_section('VERSE')
        track = self.track.raw
        parameter = track['effects']['slots']['0']['parameters'][0]
        for owner, field in (
            (track, 'name'),
            (track, 'instrument_definition'),
            (track['drum_lanes']['lanes'][0], 'name'),
            (parameter, 'name'),
            (self.project.raw['sections'][0], 'name'),
        ):
            previous = owner[field]
            for text in ('A\0B', 'A\0'):
                owner[field] = text
                with self.assertRaisesRegex(InvalidValueError, 'zero byte'):
                    self.project.encode_project_files()
            owner[field] = previous

    def test_non_finite_numbers(self):
        track = self.track.raw
        row = track['effects']['slots']['0']['rows'][0]
        for owner, field in (
            (self.project.raw, 'bpm'),
            (track, 'elasticity'),
            (row, 'offset'),
            (row, 'depth'),
        ):
            previous = owner[field]
            for number in (float('nan'), float('inf'), -float('inf')):
                owner[field] = number
                with (
                    self.subTest(field=field, number=number),
                    self.assertRaisesRegex(InvalidValueError, field),
                ):
                    self.project.encode_project_files()
            owner[field] = previous
        row['depth'] = 1e42
        with self.assertRaisesRegex(InvalidValueError, 'depth'):
            self.project.encode_project_files()

    def test_track_and_pattern_choices(self):
        track = self.track.raw
        for record, field, invalid_values in (
            (track, 'live_scale', (67, 128, 255)),
            (track, 'live_play', (3, 128, 255)),
            (track, 'live_jump', (9, 10, 11, 255, {'stored': 12})),
            (track['output'], 'channel', (0, 17, 32, 256)),
            (track['drum_lanes']['lanes'][7], 'output_channel', (276, 277, 288, 289, 65535)),
            (self.pattern.raw, 'run_mode', (6, 7)),
            (self.pattern.raw, 'follow_action_1', (9, 10, 15)),
            (self.pattern.raw, 'follow_action_2', (9, 15)),
        ):
            original = record[field]
            for value in invalid_values:
                record[field] = value
                with self.subTest(field=field, value=value), self.assertRaisesRegex(InvalidValueError, field):
                    self.project.encode_project_files()
            record[field] = original
        for jump in (0, 8, 12, 16):
            self.track.live_jump = jump
            self.assertEqual(self.project.validate(), ())

    def test_chord_modifiers_and_held_notes(self):
        track = self.track.raw
        for code in (511, 767, 65535):
            track['chord_modifiers'] = [None, code]
            with self.assertRaisesRegex(InvalidValueError, 'chord_modifiers.1'):
                self.project.encode_project_files()
        track['chord_modifiers'] = [4, 8, 260, 519, 774, 1028, 1030, 1032]
        note = dict(channel=1, pitch='C4', velocity=100)
        for count in (9, 16):
            track['held_notes'] = [note] * count
            document = self.project.to_dict()
            warnings = []
            codec.encode_project_files(document, warnings.append)
            self.assertTrue(any('held_notes' in warning for warning in warnings))
            self.track.held_notes = [(1, 'C4', 100)] * count
            self.assertEqual(self.project.encode_project_files(), codec.encode_project_files(document))
        with self.assertRaises(CapacityError):
            self.track.held_notes = [(1, 'C4', 100)] * 17
        for count in (17, 32, 100):
            track['held_notes'] = [note] * count
            with self.assertRaisesRegex(InvalidValueError, 'held_notes'):
                self.project.encode_project_files()

    def test_event_choices_in_all_collections(self):
        self.project.tracks[1].set_type('DRUM')
        self.project.tracks[2].set_type('MPE')
        for event in (
            self.pattern.add_note(60, position_in_ticks=0),
            self.project.tracks[1].current_pattern.add_hit(0, position_in_ticks=0),
            self.project.tracks[2].current_pattern.add_note(60, position_in_ticks=0),
        ):
            for field, value in (('math', 69), ('roll', 11), ('roll', {'stored': 255})):
                original = event.raw[field]
                event.raw[field] = value
                with self.assertRaisesRegex(InvalidValueError, field):
                    self.project.encode_project_files()
                event.raw[field] = original
        self.assertEqual(self.project.validate(), ())

    def test_automation_settings_in_json_and_python(self):
        lane = self.track.add_cc_automation_lane(74)
        pattern = lane.raw['patterns'][1]
        pattern.update(muted=255, interpolate=2, locked=2)
        self.project.encode_project_files()
        pattern.update(muted=False, interpolate=True, locked=False)
        for field, value in (('interpolate', 255), ('locked', 255), ('max_rate', 0), ('max_rate', 5)):
            original = pattern[field]
            pattern[field] = value
            path = f'autom.dat tracks.0.lanes.0.patterns.1.{field}'
            self.assertIn(path, [issue.path for issue in self.project.validate()])
            with self.assertRaisesRegex(InvalidValueError, path):
                self.project.encode_project_files()
            pattern[field] = original
        document = self.project.to_dict()
        content = document['files']['autom.dat']['content']
        content['tracks'][0]['lanes'][0]['patterns'][1]['max_rate'] = 193
        with self.assertRaisesRegex(InvalidValueError, 'max_rate'):
            codec.encode_project_files(document)

    def test_project_settings(self):
        for mode in (3, 128, 255, {'stored': 3}):
            self.project.raw['pattern_mode'] = mode
            with self.assertRaisesRegex(InvalidValueError, 'pattern_mode'):
                self.project.encode_project_files()
        self.project.pattern_mode = 'PERFORM'
        self.project.track_order = reversed(self.project.tracks)
        self.project.encode_project_files()
        self.track.raw['number'] = 2
        with self.assertRaisesRegex(InvalidValueError, 'number'):
            self.project.encode_project_files()

    def test_pattern_number_must_match_position_within_track(self):
        pattern = self.project.tracks[3].patterns[0]
        for number in (1, 15, 16, 255):
            pattern.raw['number'] = number
            with (
                self.subTest(number=number),
                self.assertRaisesRegex(InvalidValueError, r'tracks\.3\.patterns\.0\.number'),
            ):
                self.project.encode_project_files()
        pattern.raw['number'] = 0
        self.project.encode_project_files()

    def test_song_references_use_section_numbers(self):
        section = self.project.add_section('VERSE')
        self.project.add_section('CHORUS')
        self.project.song.append_section(section, duration_in_bars=1)
        self.project.song.append_section(section, duration_in_bars=2)
        document = self.project.to_dict()
        settings = document['files']['project.dat']['content']
        settings['song'][1]['section'] = 255
        with self.assertRaisesRegex(InvalidValueError, r'song\.1\.section.*255'):
            codec.encode_project_files(document)
        settings['sections'][0]['number'] = 255
        with self.assertRaisesRegex(InvalidValueError, r'song\.0\.section.*0'):
            codec.encode_project_files(document)
        settings['song'][0]['section'] = 255
        encoded = codec.encode_project_files(document)
        saved = codec.decode_project_file('project.dat', encoded['project.dat'])['content']
        self.assertEqual([entry['section'] for entry in saved['song']], [255, 255])

    def test_track_order_allows_repeats_and_rejects_missing_tracks(self):
        order = self.project.raw['track_order']
        order[2] = 15
        encoded = self.project.encode_project_files()
        saved = codec.decode_project_file('project.dat', encoded['project.dat'])['content']
        self.assertEqual(saved['track_order'], order)
        self.project.track_order = order
        self.assertEqual(self.project.encode_project_files(), encoded)
        order = self.project.raw['track_order']
        for number in (16, 255):
            order[2] = number
            with self.subTest(number=number), self.assertRaisesRegex(InvalidValueError, r'track_order\.2'):
                self.project.encode_project_files()

    def test_drum_pitches_include_lane_note_and_transpose(self):
        self.track.set_type('DRUM')
        self.track.drum_lanes[0].note = 36
        hit = self.pattern.add_hit(0, position_in_ticks=0)
        for transpose in (-36, 91):
            hit.raw['transpose'] = transpose
            self.project.encode_project_files()
        for transpose in (-37, -127, -128, 92, 127):
            hit.raw['transpose'] = transpose
            with self.assertRaisesRegex(InvalidValueError, 'transpose'):
                self.project.encode_project_files()
        hit.raw['transpose'] = 0
        for lane in (16, 128, 255):
            hit.raw['lane'] = lane
            with self.assertRaisesRegex(InvalidValueError, 'lane'):
                self.project.encode_project_files()

    def test_repeated_track_and_pattern_numbers(self):
        self.pattern.add_note(60, position_in_ticks=0)
        self.track.add_cc_automation_lane(1)
        self.project.tracks[1].set_type('DRUM')
        self.project.tracks[1].current_pattern.add_hit(0, position_in_ticks=0)
        self.project.tracks[2].set_type('MPE')
        self.project.tracks[2].current_pattern.add_note(60, position_in_ticks=0)
        document = self.project.to_dict()
        for name in ('notes.dat', 'drums.dat', 'mpe.dat', 'autom.dat'):
            tracks = document['files'][name]['content']['tracks']
            for records in (tracks, tracks[0].get('patterns', [])):
                if records:
                    records.append(records[0])
                    with self.subTest(name=name), self.assertRaisesRegex(InvalidValueError, 'repeats'):
                        codec.encode_project_files(document)
                    with self.assertRaisesRegex(InvalidValueError, 'repeats'):
                        Project.from_dict(document).encode_project_files()
                    records.pop()

    def test_shared_memory_limits(self):
        self.pattern.add_note(60, position_in_ticks=0)
        drum = self.project.tracks[1]
        drum.set_type('DRUM')
        drum.current_pattern.add_hit(0, position_in_ticks=0)
        for track in self.project.tracks[2:4]:
            track.set_type('MPE')
            track.current_pattern.add_note(60, position_in_ticks=0)
        for number in (1, 2):
            self.track.add_cc_automation_lane(number).add_point(0, position_in_ticks=0, value=42)
        pools = codec.FORMAT_DEFINITION['files']['memory_pools']
        for name, occupied_slots in (
            ('notes_and_hits', 2),
            ('mpe_notes', 2),
            ('curve_points', 6),
            ('automation_points', 2),
        ):
            with self.subTest(pool=name), patch.dict(pools[name], max_elements=occupied_slots + 1):
                self.project.encode_project_files()
                pools[name]['max_elements'] = occupied_slots
                with self.assertRaisesRegex(CapacityError, name):
                    self.project.encode_project_files()

    def test_bad_velocity_stops_cli_before_writing(self):
        self.pattern.add_note(60, position_in_ticks=0)
        document = self.project.to_dict()
        note = document['files']['notes.dat']['content']['tracks'][0]['patterns'][0]['notes'][0]
        note['velocity'] = 200
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'input.json'
            source.write_text(json.dumps(document), encoding='utf-8')
            output = Path(directory) / 'OUTPUT'
            output.mkdir()
            for command, destination in (('encode', output), ('upgrade', output / 'output.json')):
                result = subprocess.run(
                    ['hapax2json', command, source, destination], capture_output=True, text=True
                )
                self.assertEqual(result.returncode, 1)
                self.assertIn('velocity', result.stderr)
                self.assertNotIn('Traceback', result.stderr)
                self.assertFalse(list(output.iterdir()))

    def test_invalid_sequences_leave_the_project_unchanged(self):
        lane = self.track.add_cc_automation_lane(74)
        before = self.project.to_dict()
        for setting_owner, field, value in (
            (self.project, 'track_order', None),
            (self.track, 'held_notes', [(1, 2)]),
            (self.track, 'held_notes', 5),
            (self.track, 'chord_modifiers', True),
            (lane, 'row_values', 1.5),
        ):
            with self.subTest(field=field), self.assertRaises(InvalidValueError):
                setattr(setting_owner, field, value)
        self.assertEqual(self.project.to_dict(), before)

    def test_import_error_names_the_field(self):
        self.pattern.add_note(60, position_in_ticks=0)
        document = self.project.to_dict()
        note = document['files']['notes.dat']['content']['tracks'][0]['patterns'][0]['notes'][0]
        note['velocity'] = 256
        with self.assertRaisesRegex(InvalidValueError, 'notes.dat tracks.0.patterns.0.notes.0.velocity'):
            Project.from_dict(document)
