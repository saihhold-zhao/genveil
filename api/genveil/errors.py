class MediaError(Exception):
    """Recoverable input/processing failure. Callers must fail closed."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(code)
