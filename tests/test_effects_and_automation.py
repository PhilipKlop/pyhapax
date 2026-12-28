
from editing_case import EditingCase

from pyhapax import DomainError, Project, codec


class EffectsAndAutomationTests(EditingCase):
    def test_automation_points_settings_and_removal(self):
        lane = self.track.add_cc_automation_lane(74)
        lane.default = 20
        first = lane.add_point(0, position_in_ticks=0, value=1)
        second = lane.add_point(self.pattern, position_in_beats=1, value=2)
        first.position_in_sixteenth_notes = 5
        first.value = 77
        lane.copy_points(0, 1)
        lane.remove_point(second)
        lane.set_settings(1, interpolate=False, muted=True, locked=True, max_rate='24PPQN')
        locked_point = lane.get_points(1)[0]
        with self.assertRaises(DomainError):
            locked_point.value = 64
        with self.assertRaises(DomainError):
            locked_point.position_in_ticks = 0
        with self.assertRaises(DomainError):
            lane.add_point(16, position_in_ticks=0, value=1)
        with self.assertRaises(DomainError):
            lane.add_point(0, position_in_ticks=0, value=128)
        with self.assertRaises(DomainError):
            self.track.add_cc_automation_lane(74)
        loaded = self.reopen().tracks[0].automation_lanes[0]
        self.assertEqual(loaded.default, 20)
        self.assertEqual(loaded.get_settings(1), lane.get_settings(1))
        self.assertEqual([point.value for point in loaded.get_points(1)], [2, 77])
        self.assertEqual(len(loaded.raw['patterns']), 17)
        lane.clear_points(0)
        self.track.remove_automation_lane(lane)
        self.assertEqual(self.project.to_dict()['files']['autom.dat']['content']['tracks'], [])

    def test_effect_labels_locks_and_automation(self):
        effect = self.track.add_effect('ARP')
        effect.set_parameter('STYLE', 'UP')
        effect.set_parameter('RATE', '1/16')
        effect.lock_parameter(1, 'RATE', '1/32')
        effect.lock_parameter(1, 'STYLE', 0)
        effect.lock_parameter(2, 'SYNC', 0)
        self.assertFalse(effect.is_parameter_active('RATE', pattern=2))
        self.assertTrue(effect.is_parameter_active('RATE', pattern=1))
        self.track.select_pattern(1)
        self.assertEqual(effect.raw['parameters'][0]['current'], 0)
        lane = effect.add_automation_lane('RATE')
        lane.add_point(0, position_in_ticks=12, value='1/16')
        with self.assertRaises(DomainError):
            lane.default = 65536
        with self.assertRaises(DomainError):
            effect.set_parameter('STYLE', 'NO SUCH STYLE')
        loaded = self.reopen().tracks[0]
        self.assertEqual(loaded.automation_lanes[0].get_points(0)[0].value, 7)
        arp = loaded.effects[1]
        self.assertEqual(arp.get_parameter('RATE'), 7)
        self.assertEqual(arp.get_parameter('RATE', pattern=1), 9)
        arp.unlock_parameter(1, 'STYLE')
        self.assertEqual(arp.get_parameter('STYLE', pattern=1), 1)
        arp.set_parameter('ON/OFF', 'OFF')
        self.assertTrue(arp.raw['muted'])

    def test_all_effect_defaults_and_slot_capacity(self):
        formats = codec.FORMAT_DEFINITION
        release = codec.hapaxformat.get_latest_firmware_release(formats)
        effects = formats['releases'][release]['effect_parameter_defaults']
        for index, name in enumerate(name for name in effects if name != 'MATRIX'):
            effect = self.project.tracks[index // 7].add_effect(name)
            for parameter, _, default in effects[name]:
                self.assertEqual(effect.get_parameter(parameter), default)
        with self.assertRaises(DomainError):
            self.track.add_effect('ARP')
        self.reopen()

    def test_automation_destination_types(self):
        destinations = [
            ('PC', {}, 127),
            ('AFTERTOUCH', {}, 90),
            ('VELOCITY', {}, 79),
            ('PITCHBEND', {}, 8192),
            ('CV IN', dict(number=2), 65535),
            ('CV OUT', dict(number=3), 6550),
            ('CC PAIR', dict(first_number=8, second_number=40), 8192),
            ('NRPN', dict(msb=7, lsb=42, bits=14), 16383),
            ('NRPN', dict(msb=1, lsb=0, bits=7), 127),
            ('VOID', dict(number=1), 22),
        ]
        for destination_type, fields, value in destinations:
            lane = self.track.add_automation_lane(destination_type, **fields)
            lane.add_point(0, position_in_ticks=0, value=value)
        for destination_type, fields in [
            ('CC', {}),
            ('POLY AFTERTOUCH', dict(key=60)),
            ('PITCHBEND', dict(number=1)),
            ('NRPN', dict(msb=0, lsb=2, bits=8)),
        ]:
            with self.assertRaises(DomainError):
                self.track.add_automation_lane(destination_type, **fields)
        saved = self.reopen().tracks[0]
        self.assertEqual(
            [lane.get_points(0)[0].value for lane in saved.automation_lanes],
            [item[2] for item in destinations],
        )
        self.assertEqual(
            saved.get_automation_lane_by_name('NRPN 7:42 (14-bit)').get_points(0)[0].value, 16383
        )

    def test_reorder_duplicate_and_remove_effects(self):
        arp = self.track.add_effect('ARP')
        echo = self.track.add_effect('ECHO')
        arp.lock_parameter(0, 'ON/OFF', 1)
        arp.muted = True
        arp.add_automation_lane('RATE')
        echo.move_to(1)
        self.assertEqual((echo.slot, arp.slot), (1, 2))
        copied = arp.duplicate()
        copied.muted = False
        self.assertTrue(arp.muted)
        self.assertEqual(self.track.get_automation_lane_by_name('ARP RATE').destination, 'FX')
        with self.assertRaises(DomainError):
            self.track.get_effect_by_name('ARP')
        with self.assertRaises(DomainError):
            self.track.remove_effect(arp)
        self.track.remove_effect(arp, remove_references=True)
        with self.assertRaises(DomainError):
            self.track.remove_effect(arp)
        with self.assertRaises(DomainError):
            self.track.effects[0].move_to(1)
        saved = self.reopen().tracks[0]
        self.assertEqual(saved.automation_lanes, ())
        self.assertFalse(saved.get_effect_by_name('ARP').muted)
        self.assertEqual(saved.get_effect_by_name('ARP').slot, 3)

    def test_modulation_and_assignments_follow_effects(self):
        self.project.lfo_a.waveform = 'RAMP'
        self.project.lfo_a.rate = '1/8'
        self.project.lfo_b.sync = False
        self.project.lfo_b.free_rate = 48
        self.project.lfo_b.phase = -20
        arp = self.track.add_effect('ARP')
        row = self.track.matrix_rows[1]
        row.set_source('LFO', lfo='A')
        row.set_destination('FX', effect=arp, parameter='RATE')
        row.depth = -25.5
        row.offset = 21.3
        row.polarity = '+'
        self.track.matrix_rows[2].set_source('CC', number=74)
        self.track.matrix_rows[2].consume = True
        self.track.matrix_rows[2].set_destination('CC', number=71)
        modulator = self.track.add_effect('LFO')
        modulator.set_destination('FX', effect=arp, parameter='RATE')
        envelope = self.track.add_effect('ENV')
        envelope.set_destination('CC', number=7)
        with self.assertRaises(DomainError):
            self.project.tracks[1].set_assignment(0, 'FX', effect=arp, parameter='RATE')
        self.track.set_assignment(7, 'FX', effect=arp, parameter='RATE')
        self.track.set_instrument_default('FX', '1/16', effect=arp, parameter='RATE')
        self.track.set_instrument_default('CC', 56, number=7)
        self.track.set_instrument_default('CC', 58, number=7)
        modulator.move_to(1)
        saved = self.reopen()
        self.assertEqual((saved.lfo_a.rate, saved.lfo_b.phase), ('1/8', -20))
        track = saved.tracks[0]
        route = track.matrix_rows[1]
        self.assertEqual(route.source, dict(type='LFO', lfo='A'))
        self.assertAlmostEqual(route.depth, -25.5, places=5)
        self.assertEqual((route.offset, route.polarity), (21.3, '+'))
        self.assertEqual(route.destination, track.assignments[7])
        self.assertEqual(route.destination, track.get_effect_by_name('LFO').destination)
        self.assertEqual([entry['value'] for entry in track.instrument_defaults], [7, 58])
        self.track.remove_effect(arp, remove_references=True)
        self.assertIsNone(self.track.assignments[7])
        self.assertIsNone(row.destination)
        self.assertIsNone(modulator.destination)
        self.track.set_instrument_default('CC', None, number=7)
        self.assertEqual(self.track.instrument_defaults, [])
        self.reopen()

    def test_lane_reassignment_and_deep_copy(self):
        lane = self.track.add_automation_lane('PITCHBEND')
        self.assertEqual(lane.name, 'PITCHBEND')
        lane.row_values = range(8)
        lane.default = 80
        point = lane.add_point(0, position_in_ticks=0, value=8192)
        with self.assertRaises(DomainError):
            lane.set_destination('CC', number=1)
        self.assertEqual(lane.destination, 'PITCHBEND')
        point.value = 127
        lane.set_destination('CC', number=1)
        copied = lane.copy_to(self.project.tracks[1])
        lane.clear_points(0)
        lane.row_values = None
        with self.assertRaises(DomainError):
            lane.copy_to(self.project.tracks[1])
        with self.assertRaises(DomainError):
            copied.row_values = [1, 2]
        saved = self.reopen().tracks[1].automation_lanes[0]
        self.assertEqual(saved.row_values, tuple(range(8)))
        self.assertEqual(saved.get_points(0)[0].value, 127)

    def test_effect_parameter_discovery(self):
        from pyhapax import EFFECT_TYPES

        for name in EFFECT_TYPES:
            track = Project.create().tracks[0]
            effect = track.effects[0] if name == 'MATRIX' else track.add_effect(name)
            for parameter in effect.parameter_names:
                values = effect.get_parameter_values(parameter)
                self.assertIn(effect.get_parameter(parameter), values)
                for value in (values[0], values[-1]):
                    self.assertIsInstance(effect.format_parameter_value(parameter, value), str)

    def test_effect_labels_preserve_exact_values(self):
        from pyhapax import InvalidValueError

        arp = self.track.add_effect('ARPOLY')
        self.assertEqual(arp.format_parameter_value('SPEED I', 768, panel_only=True), '1/1')
        self.assertEqual(arp.format_parameter_value('SPEED I', 768), '1/1 [768]')
        self.assertEqual(arp.parse_parameter_value('SPEED I', '1/1'), 576)
        arp.set_parameter('SPEED I', '1/1 [768]')
        with self.assertRaises(InvalidValueError):
            arp.set_parameter('SPEED I', '1/2 [768]')
        self.assertEqual(arp.get_parameter('SPEED I'), 768)
        matrix = self.track.effects[0]
        matrix.set_parameter('Mod Depth 1', matrix.format_parameter_value('Mod Depth 1', 42))
        self.assertEqual(matrix.get_parameter('Mod Depth 1'), 42)
        self.assertEqual(self.reopen().tracks[0].get_effect_by_name('ARPOLY').get_parameter('SPEED I'), 768)
