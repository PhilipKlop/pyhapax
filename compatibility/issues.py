from dataclasses import dataclass


@dataclass(frozen=True)
class ValidationIssue:
    path: str
    message: str

    def __str__(self):
        return f'{self.path}: {self.message}'
