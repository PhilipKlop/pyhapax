import json
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import pyhapax
from pyhapax import codec
from pyhapax.codec import hapaxformat


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
EXAMPLES_DIRECTORY = REPOSITORY_ROOT / "examples"
NIGHT_DRIVE_FOLDER = EXAMPLES_DIRECTORY / "NIGHT DRIVE 2026"


def read_project_files(folder):
    return {path.name: path.read_bytes() for path in folder.glob("*.dat")}


class LibraryConversionTests(unittest.TestCase):
    def test_find_compatible_firmware_releases(self):
        document = codec.decode_project(NIGHT_DRIVE_FOLDER)
        self.assertEqual(codec.find_compatible_firmware_releases(document), ["3.20", "3.21", "3.22"])
        document["files"]["project.dat"]["versions"]["project"] = "unknown"
        self.assertEqual(codec.find_compatible_firmware_releases(document), [])

    def test_importing_a_domain_type_does_not_load_the_codec(self):
        subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; sys.modules['pyhapax.codec'] = None; "
                "from pyhapax import Note, Pattern, Track, InvalidValueError, parse_note_number; "
                "assert parse_note_number('C5') == 60",
            ],
            check=True,
        )

    def test_device_definitions_load_without_editing_or_conversion(self):
        subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; sys.modules['pyhapax.domain'] = sys.modules['pyhapax.codec'] = None; "
                "from pyhapax.definitions import get_table; assert get_table('PATTERN_MODES')",
            ],
            check=True,
        )

    def test_domain_and_compatibility_checks_run_without_the_codec(self):
        subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; sys.modules['pyhapax.codec'] = None; "
                "from pyhapax.domain.project import ProjectEditor; "
                "from pyhapax.compatibility.validation import iter_encoding_issues; "
                "from pyhapax.definitions import FORMAT_DEFINITION; "
                "from pyhapax.storage import ProjectData; "
                "files = {name: entry['content'] for name, entry in FORMAT_DEFINITION['new-project']['files'].items()}; "
                "project = ProjectEditor(ProjectData(files), panel=None); "
                "project.tracks[0].patterns[0].add_note(60, position_in_ticks=0); "
                "assert not list(iter_encoding_issues(FORMAT_DEFINITION, files))",
            ],
            check=True,
        )

    def test_codec_runs_without_project_objects_or_cli(self):
        subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; sys.modules['pyhapax.domain.project'] = sys.modules['hapax2json'] = None; "
                "from pyhapax import codec; "
                "document = codec.decode_project(sys.argv[1]); codec.encode_project_files(document)",
                str(NIGHT_DRIVE_FOLDER),
            ],
            cwd=Path(pyhapax.__file__).resolve().parents[1],
            check=True,
        )

    def test_open_project_without_command_line_module(self):
        subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; sys.modules['hapax2json'] = None; from pyhapax import Project; "
                "Project.open(sys.argv[1]).to_dict()",
                str(NIGHT_DRIVE_FOLDER),
            ],
            cwd=Path(pyhapax.__file__).resolve().parents[1],
            check=True,
        )

    def test_convert_examples_without_changing_binary_files(self):
        for folder in EXAMPLES_DIRECTORY.iterdir():
            if not folder.is_dir() or not (folder / "project.dat").exists():
                continue
            with self.subTest(project=folder.name), tempfile.TemporaryDirectory() as output:
                json_path = Path(output) / "copy.json"
                codec.write_project_json(json_path, codec.decode_project(folder))
                self.assertEqual(json_path.read_bytes(), folder.with_suffix(".json").read_bytes())
                codec.write_project_files(output, codec.read_project_json(json_path))
                self.assertEqual(read_project_files(Path(output)), read_project_files(folder))


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.project = pyhapax.Project.create()
        self.track = self.project.tracks[0]
        self.pattern = self.track.patterns[0]

    def test_editing_api_uses_musical_collections(self):
        project = pyhapax.Project()
        self.assertEqual(project.to_dict(), self.project.to_dict())
        pattern = project.tracks[0].patterns[0]
        note = pattern.add_note(60, position_in_ticks=0)
        self.assertFalse(hasattr(project, 'files'))
        self.assertFalse(hasattr(pattern, 'get_pattern_events'))
        self.assertFalse(hasattr(note, 'file_name'))
        self.assertFalse(hasattr(note, 'event_key'))
        with self.assertRaises(TypeError):
            pyhapax.Project({})

    def test_deep_copy_preserves_project_links_and_independent_data(self):
        self.pattern.add_note(60, position_in_ticks=0, velocity=70)
        self.track.add_cc_automation_lane(74)
        duplicate = deepcopy(self.project)
        track = duplicate.tracks[0]
        self.assertIs(track.project, duplicate)
        track.patterns[0].notes[0].velocity = 91
        self.assertEqual(self.pattern.notes[0].velocity, 70)
        self.assertEqual(track.patterns[0].notes[0].velocity, 91)
        track.add_cc_automation_lane(75)
        self.assertEqual(len(self.track.automation_lanes), 1)
        self.assertEqual(duplicate.validate(), ())

    def test_sixteenth_note_timing_is_independent_of_meter_and_zoom(self):
        note = self.pattern.add_note("C2", position_in_ticks=192, length_in_ticks=72)
        for signature, sixteenth_notes_per_bar in (("4/4", 16), ("7/8", 14)):
            self.project.raw["time_signature"] = signature
            for zoom in ("/16", "X1", "X48"):
                with self.subTest(signature=signature, zoom=zoom):
                    self.track.raw["step_resolution"] = zoom
                    self.assertEqual(self.project.sixteenth_notes_per_bar, sixteenth_notes_per_bar)
                    self.assertEqual(note.position_in_sixteenth_notes, 4)
                    self.assertEqual(note.length_in_sixteenth_notes, 1.5)

    def test_save_and_reopen_edited_project(self):
        self.project.bpm = 123.4
        self.track.name = "LEAD"
        self.pattern.length_in_sixteenth_notes = 32
        note = self.pattern.add_note("C5", position_in_ticks=48, length_in_ticks=72)
        note.pitch, note.velocity, note.chance = "D#5", 112, 80
        with tempfile.TemporaryDirectory() as temporary_directory:
            folder = Path(temporary_directory) / "SESSION 1"
            self.project.save(folder)
            loaded = pyhapax.Project.open(folder)
        self.assertEqual(loaded.bpm, 123.4)
        self.assertEqual(loaded.tracks[0].name, "LEAD")
        pattern = loaded.tracks[0].patterns[0]
        self.assertEqual(pattern.length_in_sixteenth_notes, 32)
        self.assertIs(pattern.raw["length_set_by_hand"], True)
        (note,) = pattern.notes
        self.assertEqual((note.name, note.pitch, note.velocity, note.chance), ("Eb5", 63, 112, 80))
        self.assertEqual((note.position_in_sixteenth_notes, note.length_in_sixteenth_notes, note.position_in_beats), (1, 1.5, 0.25))

    def test_removing_one_duplicate_preserves_the_other_and_cleans_empty_patterns(self):
        last_pattern = self.project.tracks[15].patterns[15]
        last_pattern.add_note(60, position_in_ticks=96)
        first_duplicate = last_pattern.add_note(61, position_in_ticks=0)
        second_duplicate = last_pattern.add_note(62, position_in_ticks=0)
        second_duplicate.raw["pitch"] = first_duplicate.name
        last_pattern.add_note(62, position_in_ticks=0)
        self.pattern.add_note(0, position_in_ticks=0, velocity=0, chance=0)
        self.assertEqual([remaining_note.pitch for remaining_note in last_pattern.notes], [61, 61, 62, 60])
        last_pattern.remove_note(second_duplicate)
        self.assertIs(last_pattern.notes[0].raw, first_duplicate.raw)
        with self.assertRaises(pyhapax.DomainError):
            last_pattern.remove_note(second_duplicate)
        with self.assertRaises(pyhapax.DomainError):
            last_pattern.remove_note(self.pattern.notes[0])
        for note in last_pattern.notes:
            last_pattern.remove_note(note)
        tracks = self.project.to_dict()["files"]["notes.dat"]["content"]["tracks"]
        self.assertEqual([track["track"] for track in tracks], [0])
        remaining_note = self.pattern.notes[0]
        self.assertEqual(
            (remaining_note.velocity, remaining_note.chance, remaining_note.length_in_ticks),
            (0, 0, self.track.raw["new_note_length_in_ticks"]),
        )

    def test_invalid_edits_leave_project_unchanged(self):
        before = self.project.encode_project_files()
        for target, attribute, value in [
            (self.project, "bpm", 123.45),
            (self.project, "bpm", False),
            (self.track, "name", "A\0B"),
            (self.track, "name", "⌘"),
            (self.pattern, "length_in_sixteenth_notes", 0),
        ]:
            with self.subTest(attr=attribute, value=value), self.assertRaises(pyhapax.DomainError):
                setattr(target, attribute, value)
        for arguments in (
            {"pitch": 128},
            {"pitch": True},
            {"pitch": "H2"},
            {"velocity": -1},
            {"position_in_ticks": 65536},
            {"length_in_ticks": -1},
            {"chance": 101},
        ):
            with self.subTest(kwargs=arguments), self.assertRaises(pyhapax.DomainError):
                self.pattern.add_note(**{"pitch": 0, "position_in_ticks": 0, **arguments})
        self.assertEqual(self.project.encode_project_files(), before)

    def test_project_dictionary_is_detached_and_accepts_legacy_values(self):
        self.pattern.add_note("F3", position_in_ticks=0)
        document = self.project.to_dict()
        note = document["files"]["notes.dat"]["content"]["tracks"][0]["patterns"][0]["notes"][0]
        self.assertEqual(document["format_version"], 1)
        project = document["files"]["project.dat"]["content"]
        self.assertEqual(project["bpm"], self.project.bpm)
        self.assertEqual(project["tracks"][0]["patterns"][0]["length_in_sixteenth_notes"], self.pattern.length_in_sixteenth_notes)
        self.assertEqual(note["position_in_ticks"], 0)
        self.assertEqual(note["length_in_ticks"], self.pattern.notes[0].length_in_ticks)
        self.assertIs(note["muted"], False)
        self.assertIs(note["infinite"], False)
        self.assertEqual(note["pitch"], "F3")
        note.update(pitch="F 3", muted=0, infinite=0)
        self.assertEqual(
            pyhapax.Project.from_dict(document).encode_project_files(), self.project.encode_project_files()
        )
        note["velocity"] = 1
        self.assertNotEqual(self.pattern.notes[0].velocity, 1)

    def test_pattern_settings_survive_binary_round_trip(self):
        document = self.project.to_dict()
        track = document["files"]["project.dat"]["content"]["tracks"][0]
        track["program_change_pre_send"] = True
        pattern = track["patterns"][0]
        settings = {
            "trigger_mode": "FREE",
            "program_change_send_mode": "ALWAYS",
            "follow_action_1": "NEXT",
            "follow_action_2": "STOP",
            "follow_action_1_probability_in_percent": 65,
        }
        pattern.update(settings)
        with tempfile.TemporaryDirectory() as temporary_directory:
            folder = Path(temporary_directory) / "SETTINGS"
            pyhapax.Project.from_dict(document).save(folder)
            saved_track = pyhapax.Project.open(folder).to_dict()["files"]["project.dat"]["content"]["tracks"][0]
        self.assertIs(saved_track["program_change_pre_send"], True)
        for field, value in settings.items():
            with self.subTest(field=field):
                self.assertEqual(saved_track["patterns"][0][field], value)

    def test_load_example_tracks_notes_automation_and_song(self):
        project = pyhapax.Project.open(NIGHT_DRIVE_FOLDER)
        drums, acid = project.tracks[:2]
        self.assertEqual((drums.type, acid.name), ("DRUM", "ACID"))
        self.assertEqual([note.name for note in acid.patterns[0].notes[:4]], ["F3", "F3", "F4", "F3"])
        self.assertTrue(acid.automation_lanes)
        self.assertTrue(project.song)
        with self.assertRaises(pyhapax.DomainError):
            drums.patterns[0].add_note("F3", position_in_ticks=0)

    def test_new_projects_and_exports_are_independent(self):
        self.track.name = "LEAD"
        self.assertIsNone(pyhapax.Project.create().tracks[0].name)
        self.track.name = None
        self.assertEqual(self.track.display_name, "TRACK 1")
        self.track.raw["new_note_velocity"] = 82
        note = self.pattern.add_note(60, position_in_ticks=0)
        self.assertEqual(note.velocity, 82)
        with self.assertRaises(pyhapax.DomainError):
            note.velocity = 128
        self.assertEqual(note.velocity, 82)
        self.pattern.remove_note(note)
        self.assertEqual(self.project.to_dict()["files"]["notes.dat"]["content"]["tracks"], [])

    def test_round_trip_all_midi_note_numbers(self):
        for pitch in range(128):
            self.assertEqual(pyhapax.parse_note_number(pyhapax.format_note_name(pitch)), pitch)
        self.assertEqual(pyhapax.parse_note_number("C 5"), 60)


class MigrationTests(unittest.TestCase):
    def test_upgrade_reports_unknown_routing_codes(self):
        for direction in ("input", "output"):
            with self.subTest(direction=direction):
                track = {"number": 3, "output_code": 7, "output_channel": 0, "output_unused": 0}
                track[direction + "_code"] = 255
                with self.assertRaises(hapaxformat.FormatError) as error:
                    hapaxformat.upgrade_object(codec.FORMAT_DEFINITION, "track", "?", track)
                self.assertEqual(error.exception.refusal, direction + "_code_refused")
                self.assertIn(f"track 4: unknown {direction} code 255", codec.format_error(error.exception))


class CommandTests(unittest.TestCase):
    def setUp(self):
        temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_directory.cleanup)
        self.root = Path(temporary_directory.name)

    def run_cli(self, *args, success=True):
        result = subprocess.run(["hapax2json", *args], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0 if success else 1, result.stderr)
        return result

    def test_command_help(self):
        for flag in ("--help", "-h"):
            with self.subTest(flag=flag):
                result = self.run_cli(flag)
                self.assertEqual(result.stderr, "")
                for command in ("decode", "encode", "upgrade", "diff", "verify-roundtrip"):
                    self.assertIn(f"hapax2json {command} ", result.stdout)

    def test_verify_roundtrip_requires_exactly_one_folder(self):
        for folders in ((), (NIGHT_DRIVE_FOLDER, EXAMPLES_DIRECTORY / "WAREHOUSE 909")):
            with self.subTest(folders=folders):
                result = self.run_cli("verify-roundtrip", *folders, success=False)
                self.assertEqual(result.stdout, "")
                self.assertIn("hapax2json verify-roundtrip PROJECT_FOLDER", result.stderr.splitlines())

    def test_reject_removed_commands(self):
        for command, arguments in (
            ("check", [NIGHT_DRIVE_FOLDER]),
            ("update", [NIGHT_DRIVE_FOLDER.with_suffix(".json"), "output.json"]),
        ):
            with self.subTest(command=command):
                result = self.run_cli(command, *arguments, success=False)
                self.assertIn("hapax2json verify-roundtrip", result.stderr)
                self.assertIn("hapax2json upgrade", result.stderr)
        self.assertFalse((self.root / "output.json").exists())

    def test_examples_round_trip_byte_for_byte(self):
        for name in ("NIGHT DRIVE 2026", "WAREHOUSE 909"):
            with self.subTest(name=name):
                folder = EXAMPLES_DIRECTORY / name
                expected = read_project_files(folder)
                self.assertEqual(len(expected), 5)
                self.assertEqual(self.run_cli("verify-roundtrip", folder).stdout.count(": same"), 5)
                self.run_cli("decode", folder, "out.json")
                document = (self.root / "out.json").read_text(encoding="utf-8")
                self.assertEqual(
                    json.loads(document),
                    json.loads((EXAMPLES_DIRECTORY / (name + ".json")).read_text(encoding="utf-8")),
                )
                output_folder = self.root / "projects" / name
                self.run_cli("encode", "out.json", output_folder)
                self.assertEqual(read_project_files(output_folder), expected)

    def test_encode_refuses_a_file_as_the_project_folder(self):
        destination = self.root / "BASS"
        destination.write_bytes(b"original")
        result = self.run_cli("encode", NIGHT_DRIVE_FOLDER.with_suffix(".json"), destination, success=False)
        self.assertIn(str(destination), result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(destination.read_bytes(), b"original")

    def test_diff_and_upgrade_preserve_edited_tempo(self):
        self.run_cli("decode", NIGHT_DRIVE_FOLDER, "in.json")
        path = self.root / "in.json"
        document = json.loads(path.read_text(encoding="utf-8"))
        document["files"]["project.dat"]["content"]["bpm"] = 120.0
        path.write_text(json.dumps(document), encoding="utf-8")
        output = self.root / "EDIT"
        output.mkdir()
        (output / "project.dat").write_bytes(b"old")
        (output / "extra.txt").write_bytes(b"keep")
        self.run_cli("encode", path, "EDIT")
        self.assertEqual((output / "extra.txt").read_bytes(), b"keep")
        self.assertEqual(
            self.run_cli("diff", NIGHT_DRIVE_FOLDER, "EDIT").stdout.strip(),
            "project.dat content.bpm: 130.0 -> 120.0",
        )
        self.run_cli("upgrade", path, "updated.json")
        updated = pyhapax.Project.from_dict(
            json.loads((self.root / "updated.json").read_text(encoding="utf-8"))
        )
        self.assertEqual(updated.bpm, 120.0)

    def test_encode_reports_invalid_cv_gate_output(self):
        document = pyhapax.Project.create().to_dict()
        track = document["files"]["project.dat"]["content"]["tracks"][0]
        track["drum_lanes"]["lanes"][0]["cv_gate_output"] = 257
        path = self.root / "lane.json"
        path.write_text(json.dumps(document), encoding="utf-8")
        destination = self.root / "NEW"
        result = self.run_cli("encode", path, destination, success=False)
        self.assertFalse(destination.exists())
        self.assertIn("cv_gate_output", result.stderr)
        self.assertIn("CV/GATE", result.stderr)
        self.assertIn("CV/G 4", result.stderr)

    def test_invalid_json_and_field_do_not_overwrite(self):
        path = self.root / "input.json"
        folder = self.root / "COPY"
        pyhapax.Project.create().save(folder)
        before = read_project_files(folder)
        path.write_text("{", encoding="utf-8")
        self.assertIn("line", self.run_cli("encode", path, folder, success=False).stderr)
        document = pyhapax.Project.create().to_dict()
        document["files"]["project.dat"]["content"]["bpm"] = 900
        path.write_text(json.dumps(document), encoding="utf-8")
        self.assertIn("bpm", self.run_cli("encode", path, folder, success=False).stderr)
        self.assertEqual(read_project_files(folder), before)


if __name__ == "__main__":
    unittest.main()
