class DatasetError(Exception):
    """A problem with the user's data, worded so it can be shown to them as it is.

    `code` is for programs, `message` is for people.
    """

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message
