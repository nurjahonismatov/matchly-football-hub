class CallbackError(ValueError):
    pass


def parts(data: str | None, prefix: str, count: int) -> list[str]:
    values = (data or "").split(":")
    if len(values) != count or values[0] != prefix or any(not value for value in values):
        raise CallbackError("Invalid or expired button")
    return values


def integer(value: str) -> int:
    if not value.isdigit():
        raise CallbackError("Invalid identifier")
    parsed = int(value)
    if parsed <= 0:
        raise CallbackError("Invalid identifier")
    return parsed
