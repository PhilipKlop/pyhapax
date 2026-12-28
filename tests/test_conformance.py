import json
import unittest
from pathlib import Path

from pyhapax import codec
from pyhapax.codec import hapaxformat

FIXTURES = Path(__file__).parent / 'conformance'
PROJECTS = FIXTURES / 'projects'
FORMAT = codec.FORMAT_DEFINITION


def read_cases(name):
    cases = json.loads((FIXTURES / f'{name}.json').read_text(encoding='utf-8'))
    if not cases:
        raise ValueError(f'No cases for {name}')
    return cases


def read_expected_document(project):
    return json.loads((PROJECTS / f'{project}.json').read_text(encoding='utf-8'))


class PanelValueTests(unittest.TestCase):
    def test_format_and_parse_panel_values(self):
        for case in read_cases('panel_values'):
            with self.subTest(case=case['id']):
                field = FORMAT, case['owner'], case['path']
                context = case.get('context')
                text = hapaxformat.format_panel_value(*field, case['value'], context)
                self.assertEqual(text, case['text'])
                parsed = hapaxformat.parse_panel_value(*field, text, context)
                self.assertEqual(parsed, case.get('typed', case['value']))

    def test_reject_invalid_panel_text(self):
        for case in read_cases('invalid_panel_text'):
            with self.subTest(case=case['id']):
                with self.assertRaises(codec.FormatError) as raised:
                    hapaxformat.parse_panel_value(
                        FORMAT, case['owner'], case['path'], case['text'], case.get('context')
                    )
                self.assertEqual(raised.exception.refusal, case['refusal'])
                self.assertEqual(raised.exception.values, case['values'])

    def test_field_activity(self):
        for case in read_cases('field_activity'):
            with self.subTest(case=case['id']):
                active = hapaxformat.is_field_active(FORMAT, case['owner'], case['path'], case['context'])
                self.assertIs(active, case['used'])

    def test_absent_values(self):
        for case in read_cases('absent_values'):
            with self.subTest(case=case['id']):
                arguments = FORMAT, case['owner'], case['path'], case.get('context')
                if 'refusal' in case:
                    with self.assertRaises(codec.FormatError) as raised:
                        hapaxformat.get_absent_value(*arguments)
                    self.assertEqual(raised.exception.refusal, case['refusal'])
                    self.assertEqual(raised.exception.values, case['values'])
                else:
                    self.assertEqual(hapaxformat.get_absent_value(*arguments), case['value'])

    def test_split_and_combine_panel_values(self):
        for case in read_cases('compound_values'):
            with self.subTest(case=case['id']):
                field = FORMAT, case['owner'], case['path']
                context = case.get('context')
                parts = hapaxformat.split_panel_value(*field, case['value'], context)
                self.assertEqual(parts, case['parts'])
                self.assertEqual(hapaxformat.combine_panel_value(*field, parts, context), case['value'])


class BinaryFormatTests(unittest.TestCase):
    def test_decode_and_upgrade_objects(self):
        for case in read_cases('object_upgrades'):
            with self.subTest(case=case['id']):
                object_type = case['object']
                decoded = hapaxformat.decode_object(FORMAT, object_type, bytes.fromhex(case['bytes']))
                self.assertEqual(decoded['content'], case['expected'])
                version = decoded['versions'][object_type]
                upgraded = hapaxformat.upgrade_object(FORMAT, object_type, version, decoded['content'])
                self.assertEqual(upgraded, case['updated'])

    def test_encode_binary_values(self):
        for case in read_cases('binary_values'):
            with self.subTest(case=case['id']):
                encoded = hapaxformat.encode_project_file(FORMAT, case['file'], case['entry'])
                self.assertEqual(encoded, bytes.fromhex(case['bytes']))

    def test_report_invalid_data(self):
        for case in read_cases('invalid_data'):
            with self.subTest(case=case['id']):
                with self.assertRaises(codec.FormatError) as raised:
                    match case['operation']:
                        case 'decode':
                            codec.decode_project_file(case['file'], bytes.fromhex(case['bytes']))
                        case 'encode':
                            hapaxformat.encode_project_file(FORMAT, case['file'], case['entry'])
                        case 'structure':
                            codec.upgrade_json_schema(case['text_file'])
                        case _:
                            self.fail(f"Unknown operation {case['operation']}")
                self.assertEqual(raised.exception.refusal, case['refusal'])
                self.assertEqual(raised.exception.values, case['values'])
                self.assertEqual(raised.exception.location, case.get('location'))


class ProjectFormatTests(unittest.TestCase):
    def test_decode_and_encode_reference_projects(self):
        for case in read_cases('round_trips'):
            with self.subTest(project=case['project']):
                folder = PROJECTS / case['project']
                expected = read_expected_document(case['project'])
                self.assertEqual(codec.decode_project(folder), expected)
                files = {path.name: path.read_bytes() for path in folder.glob('*.dat')}
                self.assertEqual(codec.encode_project_files(expected), files)

    def test_identify_compatible_firmware_releases(self):
        for case in read_cases('compatible_releases'):
            with self.subTest(project=case['project']):
                document = read_expected_document(case['project'])
                self.assertEqual(codec.find_compatible_firmware_releases(document), case['releases'])

    def test_upgrade_reference_projects(self):
        for case in read_cases('project_upgrades'):
            with self.subTest(project=case['project']):
                original = read_expected_document(case['project'])
                upgraded = codec.upgrade_and_normalize_project(original, case.get('settings'))
                self.assertEqual(upgraded, read_expected_document(case['expected']))
