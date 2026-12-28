from copy import deepcopy
from pathlib import Path

from editing_case import EditingCase

from pyhapax import DomainError, Project


class EditingTests(EditingCase):
    def test_routing_and_track_type_changes_preserve_events(self):
        self.pattern.add_note('C3', position_in_ticks=0)
        self.track.set_type('DRUM')
        self.pattern.add_hit('KICK', position_in_ticks=0)
        self.track.set_midi_input('USB HOST', channel=4, cable=2)
        self.track.set_midi_output(port='B', channel=10)
        self.track.select_pattern(1)
        self.track.muted = True
        loaded = self.reopen().tracks[0]
        self.assertEqual(loaded.input, {'port': 'USB HOST', 'channel': 4, 'cable': 2})
        self.assertEqual(loaded.output, {'port': 'B', 'channel': 10})
        self.assertTrue(loaded.muted)
        self.assertEqual(loaded.current_pattern.index, 1)
        self.assertEqual(len(loaded.patterns[0].hits), 1)
        loaded.set_type('POLY')
        self.assertEqual(loaded.patterns[0].notes[0].name, 'C3')

    def test_shared_mpe_output_and_channel_restoration(self):
        other = self.project.tracks[1]
        self.track.set_midi_output('A', channel=8)
        self.track.set_type('MPE')
        self.track.set_midi_input('B')
        other.set_type('MPE')
        self.track.set_mpe_zone('UPPER', 5)
        self.assertEqual(other.output['mpe_zone'], ('UPPER', 5))
        other.set_midi_output('USB DEVICE', cable=4)
        self.assertEqual(len(self.project.raw['outputs']), 2)
        self.track.set_type('AFTR')
        self.assertEqual(self.track.channel, 8)
        restored = self.reopen()
        self.assertEqual(restored.tracks[0].type, 'AFTR')
        self.assertEqual(restored.tracks[1].output['cable'], 4)
        self.assertEqual(len(restored.raw['outputs']), 1)
        other.set_type('POLY')
        self.assertEqual(self.project.raw['outputs'], [])

    def test_invalid_routing_and_selection(self):
        before = self.project.encode_project_files()
        for operation in (
            lambda: self.track.set_midi_input('C'),
            lambda: self.track.set_midi_output('A', 0),
            lambda: self.track.set_midi_output('USB HOST', cable=17),
            lambda: self.track.set_type('UNKNOWN'),
            lambda: self.track.select_pattern(-1),
            lambda: self.track.select_pattern(self.project.tracks[1].patterns[0]),
        ):
            with self.assertRaises(DomainError):
                operation()
        self.assertEqual(self.project.encode_project_files(), before)

    def test_name_lookup_and_song(self):
        self.track.name = 'BASS'
        self.assertIs(self.project.get_track_by_name('BASS'), self.track)
        self.project.tracks[1].name = 'BASS'
        with self.assertRaises(DomainError):
            self.project.get_track_by_name('BASS')
        self.project.time_signature = (7, 8)
        self.project.pattern_mode = 'PLAY SONG'
        intro = self.project.add_section('INTRO')
        intro.select_pattern(self.track, self.track.patterns[2])
        intro.mute_track(1)
        song = self.project.song
        song.append_section(intro, duration_in_bars=8)
        song.append_section(self.project.add_section('VERSE'), duration_in_sixteenth_notes=16)
        with self.assertRaises(DomainError):
            song.append_section(Project.create().add_section('INTRO'), duration_in_bars=1)
        with self.assertRaises(DomainError):
            song.append_section(intro, duration_in_bars=0.1)
        loaded = self.reopen()
        self.assertEqual(loaded.pattern_mode, 'PLAY SONG')
        self.assertEqual(loaded.song[0].duration_in_sixteenth_notes, 112)
        self.assertTrue(loaded.song[0].section.muted[1])
        self.assertEqual(loaded.get_section_by_name('INTRO').patterns[0].index, 2)
        self.assertEqual(len(song), 2)
        song[0].duration_in_bars = 2
        song.remove_entry(1)
        self.assertEqual(song[0].duration_in_sixteenth_notes, 28)
        song.clear()
        self.assertFalse(song)

    def test_track_and_pattern_settings(self):
        track = self.track
        track.new_note_length_in_ticks = 24
        track.new_note_velocity = 110
        track.new_note_utime_in_ticks = -10
        track.new_note_chance = 50
        track.live_key = 48
        track.live_scale = 'MAJ MAJOR'
        track.follow_project_scale = False
        track.live_jump = 12
        track.live_play = 'HOLD'
        track.held_notes = [(1, 'C5', 120)]
        track.chord_modifiers = [2, None, 771]
        track.elasticity = 93.25
        track.step_resolution = 'X4'
        track.step_page = 3
        track.instrument_definition = 'BASS.TXT'
        track.mono_edit = True
        track.program_change_pre_send = True
        track.quantize = '1/16'
        track.quantize_strength = 54
        track.set_cv_output('CV/GATE', 2)
        pattern = self.pattern
        pattern.set_loop(48, 144)
        pattern.program_change = 128
        pattern.bank_msb = 8
        pattern.run_mode = 'REVERSE'
        pattern.follow_action_1 = 'NEXT'
        pattern.add_note(60, position_in_ticks=0)
        for key, value in [
            ('new_note_length_in_ticks', 65536),
            ('tr16_transpose', 'OFF'),
            ('step_page', 8191),
            ('live_jump', 10),
            ('elasticity', 50.001),
            ('new_note_roll', '1/3'),
        ]:
            with self.assertRaises(DomainError):
                setattr(track, key, value)
        saved = self.reopen().tracks[0]
        self.assertEqual(saved.output, {'CV/GATE': 2})
        self.assertEqual(saved.held_notes, [(1, 'C5', 120)])
        self.assertEqual(saved.chord_modifiers, [2, None, 771])
        self.assertEqual((saved.live_key, saved.step_page, saved.elasticity), ('C4', 3, 93.25))
        pattern = saved.patterns[0]
        self.assertEqual((pattern.loop_start_in_ticks, pattern.loop_end_in_ticks), (48, 144))
        self.assertEqual(
            (pattern.program_change, pattern.bank_msb, pattern.follow_action_1), (128, 8, 'NEXT')
        )
        note = pattern.notes[0]
        self.assertEqual(
            (note.velocity, note.length_in_ticks, note.chance, note.position_in_ticks), (110, 24, 50, 0)
        )

    def test_rearrange_song_and_manage_sections(self):
        song = self.project.song
        verse = self.project.add_section('VERSE')
        intro = verse.duplicate('INTRO')
        intro.mute_track(0)
        verse.name = 'VERSE 1'
        song.append_section(verse, duration_in_bars=2)
        song.insert_section(0, intro, duration_in_bars=1)
        copy = song.duplicate_entry(1)
        copy.duration_in_bars = 4
        song.move_entry(2, 0)
        self.assertEqual([entry.duration_in_bars for entry in song], [4, 1, 2])
        with self.assertRaises(DomainError):
            self.project.remove_section(intro)
        song.remove_entry(1)
        self.project.remove_section(intro)
        saved = self.reopen()
        self.assertEqual([entry.section.name for entry in saved.song], ['VERSE 1', 'VERSE 1'])
        self.assertFalse(saved.sections[0].muted[0])

    def test_project_controls_and_track_order(self):
        from pyhapax import LIVE_SCALES, PROJECT_SCALES

        project = self.project
        project.key = 'Eb'
        project.scale = 'MAJ HARMONIC'
        project.scale_mode = 'STICK UP'
        project.quantize = '1/16'
        project.pattern_sync = 'TRACK 3'
        self.assertIn('CHROMATIC', LIVE_SCALES)
        self.assertIn('CHROMATIC', PROJECT_SCALES)
        project.scale = 'CHROMATIC'
        self.assertEqual(project.scale, 'CHROMATIC')
        project.scale = 'MAJ HARMONIC'
        project.track_order = reversed(project.tracks)
        with self.assertRaises(DomainError):
            project.track_order = [0] * 15
        saved = self.reopen()
        self.assertEqual((saved.key, saved.scale, saved.scale_mode), ('Eb', 'MAJ HARMONIC', 'STICK UP'))
        self.assertEqual((saved.quantize, saved.pattern_sync), ('1/16', 'TRACK 3'))
        self.assertEqual(saved.track_order, tuple(reversed(range(16))))
        self.assertEqual(saved.tracks[0].number, 1)

    def test_unknown_attributes_and_detached_records(self):
        section = self.project.add_section('INTRO')
        entry = self.project.song.append_section(section, duration_in_bars=1)
        effect = self.track.add_effect('ARP')
        lane = self.track.add_cc_automation_lane(1)
        point = lane.add_point(0, position_in_ticks=0, value=12)
        note = self.pattern.add_note(60, position_in_ticks=0)
        alias = self.pattern.notes[0]
        for setting_owner in [
            self.project,
            self.track,
            self.pattern,
            self.pattern.select_events(),
            note,
            effect,
            lane,
            point,
            self.track.matrix_rows[0],
            self.project.lfo_a,
            entry,
            section,
            self.project.song,
        ]:
            with self.assertRaises(AttributeError):
                setting_owner.veloctiy = 10
        self.track.remove_automation_lane(lane)
        self.track.remove_effect(effect)
        self.project.song.clear()
        self.project.remove_section(section)
        note.velocity = 74
        self.assertEqual(alias.velocity, 74)
        self.pattern.clear()
        for setting_owner, key, value in [
            (note, 'velocity', 22),
            (alias, 'pitch', 60),
            (lane, 'default', 7),
            (point, 'value', 8),
            (effect, 'muted', True),
            (entry, 'duration_in_bars', 2),
            (section, 'name', 'NEXT'),
        ]:
            with self.assertRaises(DomainError):
                setattr(setting_owner, key, value)

    def test_installed_public_types(self):
        import ast

        import pyhapax

        package = Path(pyhapax.__file__).parent
        self.assertTrue((package / 'py.typed').is_file())
        definitions = ast.parse((package / '__init__.pyi').read_text(encoding='utf-8'))
        exports = next(
            node
            for node in definitions.body
            if isinstance(node, ast.Assign) and node.targets[0].id == '__all__'
        )
        self.assertEqual(ast.literal_eval(exports.value), pyhapax.__all__)
        for name in pyhapax.__all__:
            self.assertIsNotNone(getattr(pyhapax, name))
        for definition in definitions.body:
            if isinstance(definition, ast.ClassDef) and definition.name in pyhapax.__all__:
                implementation = getattr(pyhapax, definition.name)
                for member in definition.body:
                    if isinstance(member, ast.AnnAssign):
                        self.assertTrue(hasattr(implementation, member.target.id), (definition.name, member.target.id))
                    if isinstance(member, ast.FunctionDef):
                        self.assertTrue(hasattr(implementation, member.name), (definition.name, member.name))

    def test_read_only_collections_and_identities(self):
        track = self.track
        pattern = self.pattern
        note = pattern.add_note(60, position_in_ticks=0)
        section = self.project.add_section('TEST')
        song = self.project.song
        entry = song.append_section(section, duration_in_bars=1)
        lane = track.add_cc_automation_lane(74)
        point = lane.add_point(0, position_in_ticks=0, value=1)
        effect = track.add_effect('ARP')
        for owner, attribute in [
            (self.project, 'tracks'),
            (track, 'patterns'),
            (track, 'index'),
            (track, 'project'),
            (pattern, 'index'),
            (pattern, 'track'),
            (track.drum_lanes[0], 'index'),
            (track.drum_lanes[0], 'track'),
            (track.matrix_rows[0], 'index'),
            (track.matrix_rows[0], 'track'),
            (lane, 'track'),
            (point, 'lane'),
            (point, 'pattern'),
            (effect, 'track'),
            (section, 'project'),
            (entry, 'project'),
            (song, 'project'),
            (note, 'pattern'),
            (pattern.select_events(), 'pattern'),
            (self.project.lfo_a, 'raw'),
        ]:
            with self.subTest(owner=owner, attribute=attribute), self.assertRaises(AttributeError):
                setattr(owner, attribute, 1)
        for collection in [
            self.project.tracks,
            track.patterns,
            self.project.sections,
            section.patterns,
            track.effects,
            track.drum_lanes,
            track.automation_lanes,
            lane.get_points(0),
            pattern.notes,
            pattern.hits,
            pattern.mpe_notes,
            song[:],
        ]:
            self.assertIsInstance(collection, tuple)
        with self.assertRaises(AttributeError):
            self.project.tracks.reverse()
        records = deepcopy([event.raw for event in pattern.notes])
        records[0]['velocity'] = 1
        self.assertNotEqual(note.velocity, 1)
        pattern.notes[0].velocity = 78
        self.assertEqual(self.reopen().tracks[0].current_pattern.notes[0].velocity, 78)

    def test_discover_settings_and_catch_specific_errors(self):
        from pyhapax import (
            SETTING_VALUES,
            CapacityError,
            DetachedObjectError,
            InvalidValueError,
            NameLookupError,
            get_setting_values,
        )

        self.assertTrue(all(isinstance(choices, tuple) and choices for choices in SETTING_VALUES.values()))
        self.assertIn('REVERSE', get_setting_values('pattern.run_mode'))
        self.assertIn('FILL', get_setting_values('hit.math'))
        self.assertIn('1/8', get_setting_values('lfo.rate'))
        self.assertIn('CHROMATIC', get_setting_values('project.scale'))
        self.assertNotIn('POLY AFTERTOUCH', get_setting_values('automation.destination'))
        with self.assertRaises(TypeError):
            SETTING_VALUES['project.key'] = ()
        with self.assertRaises(NameLookupError):
            get_setting_values('unknown')
        with self.assertRaises(InvalidValueError):
            self.pattern.color = 17
        with self.assertRaises(NameLookupError):
            self.project.get_track_by_name('MISSING')
        note = self.pattern.add_note(60, position_in_ticks=0)
        self.pattern.clear()
        with self.assertRaises(DetachedObjectError):
            note.velocity = 5
        for _ in range(7):
            self.track.add_effect('ARP')
        with self.assertRaises(CapacityError):
            self.track.add_effect('ARP')
