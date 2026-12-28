from ..errors import HapaxError


class DomainError(HapaxError):
    pass


class InvalidValueError(DomainError):
    pass


class DetachedObjectError(DomainError):
    pass


class NameLookupError(DomainError):
    pass


class CopyError(DomainError):
    pass


class CapacityError(DomainError):
    pass
