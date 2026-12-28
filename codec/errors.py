from ..errors import HapaxError


class CodecError(HapaxError):
    pass


class FormatError(CodecError):
    def __init__(self, refusal, **values):
        super().__init__(refusal, values)
        self.refusal = refusal
        self.values = values
        self.location = None

    def with_location(self, file_name, path):
        if self.location is None:
            field = self.values.get('field')
            self.location = {
                'file': file_name,
                'path': path + ([field] if field is not None and path[-1:] != [field] else []),
            }
        return self

    def __str__(self):
        from .hapaxformat.diagnostics import format_error

        return format_error(self)
