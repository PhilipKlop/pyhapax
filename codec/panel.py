from ..definitions import RELEASE
from . import FORMAT_DEFINITION, encode_destination, hapaxformat
from .hapaxformat.numbers import get_panel_pitch


class Panel:
    __slots__ = ()

    def identify_destination(self, destination):
        if destination.get('type') == 'FX':
            destination = dict(destination, project='A')
        return bytes(encode_destination(destination)[:6])

    def is_parameter_active(self, context):
        return hapaxformat.is_field_active(FORMAT_DEFINITION, 'parameter', ['value'], context)

    def format_parameter(self, effect, offset, value):
        try:
            return hapaxformat.format_panel_value(
                FORMAT_DEFINITION, 'parameter', ['value'], value, {'effect': effect, 'parameter': offset}
            )
        except hapaxformat.FormatError as error:
            if error.refusal in ('not_shown', 'value_not_shown'):
                return str(value)
            raise

    def parse_parameter(self, effect, offset, value):
        if effect == 'ENV' and RELEASE['effect_parameter_defaults'][effect][offset][0] == 'SIDECHAIN':
            value = get_panel_pitch(FORMAT_DEFINITION, {'names': 'PANEL_NOTE_NAMES'}, value)
        try:
            return hapaxformat.parse_panel_value(
                FORMAT_DEFINITION, 'parameter', ['value'], value, {'effect': effect, 'parameter': offset}
            )
        except hapaxformat.FormatError as error:
            if (
                error.refusal in ('not_shown', 'value_not_shown', 'text_not_shown')
                and value.isdecimal()
                and len(value) <= 5
                and self.format_parameter(effect, offset, int(value)) == value
            ):
                return int(value)
            raise
