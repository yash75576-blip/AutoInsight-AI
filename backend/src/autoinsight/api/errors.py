"""Every error reaches the browser as {"code": ..., "message": ...}, worded for the user."""


class Problem(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def not_found(what: str) -> Problem:
    return Problem(404, "not_found", f"This {what} does not exist.")
