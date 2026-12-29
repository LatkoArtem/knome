"""The language of the answers. The chat and every request set it, the agents keep both texts side by side."""
from contextvars import ContextVar

from starlette.requests import HTTPConnection

language: ContextVar[str] = ContextVar("language", default="ua")


def use_language(value: str | None) -> None:
    """ "en", "en-GB,en;q=0.9" or the code of the interface. Everything else is Ukrainian."""
    language.set("en" if (value or "").lower().startswith("en") else "ua")


async def language_of_request(connection: HTTPConnection) -> None:
    """A dependency of the whole app. The interface sends its own language, not the one of the browser."""
    use_language(connection.headers.get("accept-language"))


def say(ukrainian: str, english: str) -> str:
    return english if language.get() == "en" else ukrainian


def count(n: int, one: str, few: str, many: str) -> str:
    """The Ukrainian form after a number: 1 день, 3 дні, 12 днів."""
    if n % 10 == 1 and n % 100 != 11:
        return f"{n} {one}"
    return f"{n} {few if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else many}"


def counted(n: int, one: str) -> str:
    """The English form: 1 day, 3 days."""
    return f"{n} {one}" if n == 1 else f"{n} {one}s"
