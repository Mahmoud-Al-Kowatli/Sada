class DomainError(Exception):
    """Business rejection with a stable machine code and a public message."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
