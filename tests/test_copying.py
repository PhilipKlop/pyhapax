
from editing_case import EditingCase

from pyhapax import CopyError, DomainError, Project


class CopyingTests(EditingCase):
    def test_track_copy_checks_the_effect_type_before_replacing_the_target(self):
        for source_type, remote_type, parameter in (
            ('ARP', 'CHANCE', 'LOT'),
            ('CHANCE', 'ARP', 'RE-TRIG'),
        ):
            with self.subTest(parameter=parameter):
                project = Project.create()
                source, remote, target = project.tracks[:3]
                source.add_effect(source_type)
                effect = remote.add_effect(remote_type)
                source.add_automation_lane('FX', effect=effect, parameter=parameter)
                target.name = 'KEEP'
                before = project.to_dict()
                with self.assertRaises(CopyError):
                    target.copy_from(source)
                self.assertEqual(project.to_dict(), before)

    def test_copy_and_clear_same_track(self):
        self.pattern.color = 3
        self.pattern.add_note(50, position_in_ticks=0)
        effect = self.track.add_effect('ARP')
        effect.lock_parameter(self.pattern, 'STYLE', 'UP')
        effect.lock_parameter(1, 'RATE', '1/32')
        lane = self.track.add_cc_automation_lane(1)
        lane.add_point(0, position_in_ticks=0, value=7)
        target = self.track.patterns[1]
        target.copy_from(self.pattern)
        self.pattern.clear()
        self.assertEqual((target.color, target.raw['number'], target.notes[0].pitch), (3, 1, 50))
        self.assertEqual(lane.get_points(1)[0].value, 7)
        self.assertEqual(effect.get_parameter('STYLE', pattern=1), 1)
        self.assertEqual(effect.get_parameter('RATE', pattern=1), 7)
        self.assertEqual(effect.get_parameter('STYLE', pattern=0), 0)
        self.reopen()

    def test_copy_between_tracks_preserves_target_locks_and_lane_defaults(self):
        other = self.project.tracks[1]
        target = other.patterns[2]
        source_lane = self.track.add_cc_automation_lane(74)
        source_lane.default = 33
        source_lane.add_point(0, value=70, position_in_ticks=12)
        existing = other.add_cc_automation_lane(7)
        existing.add_point(2, value=77, position_in_ticks=0)
        existing.set_settings(2, muted=True)
        effect = other.add_effect('ARP')
        effect.lock_parameter(2, 'STYLE', 'UP')
        target.copy_from(self.pattern)
        self.assertEqual(effect.get_parameter('STYLE', pattern=2), 1)
        self.assertEqual(existing.get_points(2), ())
        self.assertTrue(existing.get_settings(2)['muted'])
        copied = other.automation_lanes[1]
        self.assertIsNone(copied.default)
        self.assertEqual(copied.get_points(2)[0].value, 70)
        self.reopen()

    def test_copy_between_projects_resolves_effect_on_destination_track(self):
        source = Project.create().tracks[1]
        effect = source.add_effect('ARP')
        lane = effect.add_automation_lane('RATE')
        lane.add_point(0, position_in_ticks=0, value='1/16')
        self.pattern.add_note(55, position_in_ticks=0)
        with self.assertRaises(DomainError):
            self.pattern.copy_from(source.patterns[0])
        self.assertEqual(self.pattern.notes[0].pitch, 55)
        self.assertEqual(self.track.automation_lanes, ())
        self.track.add_effect('ARP')
        self.pattern.copy_from(source.patterns[0])
        source.patterns[0].clear()
        copied = self.reopen().tracks[0].automation_lanes[0]
        self.assertEqual(copied.raw['destination']['track'], 0)
        self.assertEqual(copied.get_points(0)[0].value, 7)

    def test_copy_checks_drum_pitch_and_lane_capacity_before_replacing_events(self):
        other = self.project.tracks[1]
        self.track.set_type('DRUM')
        other.set_type('DRUM')
        self.track.drum_lanes[0].note = 120
        self.pattern.add_hit(0, position_in_ticks=0, transpose=7)
        other.drum_lanes[0].note = 121
        target = other.patterns[0]
        target.add_hit(0, position_in_ticks=48)
        with self.assertRaises(DomainError):
            target.copy_from(self.pattern)
        other.drum_lanes[0].note = 120
        for number in range(64):
            other.add_cc_automation_lane(number)
        self.track.add_cc_automation_lane(74)
        with self.assertRaises(DomainError):
            target.copy_from(self.pattern)
        self.assertEqual(len(other.automation_lanes), 64)
        self.assertEqual(target.hits[0].position_in_ticks, 48)

    def test_copy_track_across_projects_and_track_16(self):
        source = Project.create().tracks[0]
        source.set_type('MPE')
        source.set_mpe_zone('UPPER', 6)
        source.patterns[0].add_note(55, position_in_ticks=0)
        effect = source.add_effect('ARP')
        effect.add_automation_lane('RATE').add_point(0, value=5, position_in_ticks=0)
        target = self.project.tracks[15]
        target.tr16_transpose = 'MATCH CHORD'
        target.patterns[0].add_note(60, position_in_ticks=0)
        target.copy_from(source)
        source.patterns[0].clear()
        self.track.copy_from(target)
        saved = self.reopen().tracks
        self.assertTrue(saved[15].muted)
        self.assertEqual(saved[15].tr16_transpose, 'MATCH CHORD')
        self.assertEqual(saved[15].patterns[0].notes[0].pitch, 60)
        self.assertEqual(saved[15].automation_lanes[0].raw['destination']['track'], 15)
        self.assertEqual(saved[0].output['mpe_zone'], ('UPPER', 6))
        self.assertEqual(saved[0].patterns[0].mpe_notes[0].pitch, 55)
        self.assertEqual(saved[0].automation_lanes[0].get_points(0)[0].value, 5)

    def test_selection_and_row_copy(self):
        drums = self.project.tracks[1]
        drums.set_type('DRUM')
        drums.current_pattern.add_hit('KICK', position_in_ticks=0)
        drums.current_pattern.add_hit('KICK', position_in_beats=1)
        drums.current_pattern.select_events(lane='KICK', end_in_beats=1).remove()
        self.assertEqual(len(drums.current_pattern.hits), 1)
        for position in range(3):
            self.pattern.add_note(60, position_in_beats=position, velocity=100)
        self.pattern.add_note(60, position_in_ticks=193, velocity=32)
        chosen = self.pattern.select_events(
            pitch='C5', min_velocity=64, start_in_beats=1, end_in_sixteenth_notes=8
        )
        self.assertEqual(len(chosen), 1)
        chosen.transpose(2)
        chosen.shift(position_in_ticks=1)
        chosen.quantize(resolution_in_beats=1)
        chosen.scale_velocities(0.5)
        chosen.set_muted(True)
        self.assertEqual((chosen[0].pitch, chosen[0].velocity, chosen[0].position_in_ticks), (62, 50, 192))
        self.project.copy_pattern_row(0, 3)
        chosen.remove()
        saved = self.reopen()
        self.assertEqual(len(saved.tracks[0].patterns[0].notes), 3)
        copied = saved.tracks[0].patterns[3]
        self.assertTrue(copied.select_events(pitch=62)[0].muted)
        self.assertEqual(len(saved.tracks[1].patterns[3].hits), 1)

    def test_copy_track_checks_hidden_hits_before_changing_anything(self):
        from pyhapax import CopyError

        target = self.project.tracks[1]
        target.set_type('DRUM')
        target.drum_lanes[0].note = 60
        target.patterns[15].add_hit(0, position_in_ticks=0, transpose=12)
        target.set_type('POLY')
        self.track.drum_lanes[0].note = 120
        self.pattern.add_note(50, position_in_ticks=0)
        before = self.project.to_dict()
        with self.assertRaises(CopyError):
            target.copy_from(self.track)
        self.assertEqual(self.project.to_dict(), before)
        self.track.drum_lanes[0].note = 115
        target.copy_from(self.track)
        target.set_type('DRUM')
        hit = self.reopen().tracks[1].patterns[15].hits[0]
        self.assertEqual(hit.pitch, 127)

    def test_copy_effect_between_tracks_preserves_locks_and_routes(self):
        from pyhapax import CopyError

        arp = self.track.add_effect('ARP')
        arp.lock_parameter(1, 'RATE', '1/32')
        modulator = self.track.add_effect('ENV')
        modulator.set_destination('FX', effect=arp, parameter='RATE')
        target = self.project.tracks[1]
        with self.assertRaises(CopyError):
            modulator.copy_to(target)
        self.assertEqual(len(target.effects), 1)
        target.select_pattern(1)
        copy = arp.copy_to(target, slot=4)
        self.assertEqual(copy.slot, 4)
        self.assertNotEqual(copy.raw['effect_id'], arp.raw['effect_id'])
        with self.assertRaises(CopyError):
            arp.copy_to(target, slot=4)
        arp.unlock_parameter(1, 'RATE')
        self.assertEqual(copy.get_parameter('RATE', pattern=1), 9)
        self.assertEqual(next(parameter for parameter in copy.raw['parameters'] if parameter['name'] == 'RATE')['current'], 9)
        target.add_effect('ARP')
        route = modulator.copy_to(target)
        self.assertEqual(route.destination['track'], 1)
        self.assertEqual(route.destination['effect_id'], arp.raw['effect_id'])
        self.reopen()

    def test_copy_event_selection_between_projects(self):
        other = Project.create()
        source = other.tracks[0]
        source.set_type('MPE')
        self.track.set_type('MPE')
        first = source.current_pattern.add_note(60, position_in_ticks=60)
        first.set_expression_point('pressure', 45, position_in_ticks=0)
        source.current_pattern.add_note(67, position_in_ticks=108)
        selected = source.current_pattern.select_events(start_in_ticks=48)
        self.pattern.add_note(62, position_in_ticks=108)
        with self.assertRaises(DomainError):
            selected.copy_to(self.pattern, pitch=121)
        self.assertEqual(len(self.pattern.mpe_notes), 1)
        copied = selected.copy_to(self.pattern, position_in_beats=0.5, pitch='C6')
        self.assertEqual([(note.pitch, note.position_in_ticks) for note in copied], [(72, 108), (79, 156)])
        first.set_expression_point('pressure', 55, position_in_ticks=0)
        self.assertEqual(copied[0].curves['pressure'], [(0, 45)])
        self.assertEqual([note.pitch for note in self.reopen().tracks[0].current_pattern.mpe_notes], [62, 72, 79])
        self.assertEqual(len(copied.copy_to(self.pattern)), 2)

    def test_copy_drum_selection_is_atomic(self):
        from pyhapax import CopyError

        self.track.set_type('DRUM')
        self.pattern.add_hit(0, position_in_ticks=0)
        self.pattern.add_hit(1, position_in_ticks=96, transpose=12)
        selected = self.pattern.select_events()
        target = self.project.tracks[1]
        with self.assertRaises(CopyError):
            selected.copy_to(target.current_pattern)
        target.set_type('DRUM')
        target.drum_lanes[5].note = 120
        with self.assertRaises(DomainError):
            selected.copy_to(target.current_pattern, lane=4)
        self.assertFalse(target.current_pattern.hits)
        target.drum_lanes[5].note = 50
        target.current_pattern.resize(length_in_sixteenth_notes=1)
        result = selected.copy_to(target.current_pattern, lane=target.drum_lanes[4])
        self.assertEqual([hit.lane.index for hit in result], [4, 5])
        self.assertEqual(result[1].position_in_ticks, 96)
        self.assertEqual(target.current_pattern.length_in_ticks, 48)
        self.reopen()
