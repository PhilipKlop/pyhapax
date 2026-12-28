import tempfile
import unittest
from pathlib import Path

from pyhapax import Project, codec


class EditingCase(unittest.TestCase):
    def setUp(self):
        self.project = Project.create()
        self.track = self.project.tracks[0]
        self.pattern = self.track.patterns[0]

    def reopen(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / "EDIT"
            self.project.save(folder)
            document = codec.decode_project(folder)
            warnings = []
            codec.encode_project_files(document, warnings.append)
            self.assertEqual(warnings, [])
            return Project.open(folder)
