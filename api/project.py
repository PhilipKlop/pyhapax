import os

from .codec import conversion
from .codec.panel import Panel
from .domain.errors import InvalidValueError
from .domain.names import validate_name
from .domain.project import ProjectEditor
from .storage import ProjectData


class Project(ProjectEditor):
    __slots__ = ()

    def __init__(self):
        super().__init__(ProjectData(conversion.create_default_files()), Panel())

    @classmethod
    def create(cls):
        return cls()

    @classmethod
    def open(cls, folder, pattern_trigger='RESTART'):
        project = cls.from_dict(conversion.decode_project(folder))
        conversion.apply_load_rules(project._data.files, pattern_trigger)
        return project

    @classmethod
    def from_dict(cls, document):
        project = cls()
        conversion.import_project_document(document, project._data.files)
        return project

    def validate(self, report_warning=None):
        return conversion.validate_project(self._data.files, report_warning)

    def encode_project_files(self, report_warning=None):
        return conversion.encode_latest_project_files(self._data.files, report_warning)

    def to_dict(self):
        return conversion.export_project_document(self._data.files)

    def save(self, folder, report_warning=None):
        name = validate_name('a project name', os.path.basename(os.path.normpath(folder)))
        if name.endswith(' '):
            raise InvalidValueError(
                "a project folder's name does not end in a space: FatFs drops trailing spaces, so hapaxOS "
                'saves a project named %r in the folder %r' % (name, name.rstrip(' '))
            )
        conversion.save_project_files(folder, self._data.files, report_warning)
