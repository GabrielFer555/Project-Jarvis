
from collections.abc import Callable

from agent.brain import ping_groq
from memory.db import ping_postgres

UP_SERVICE_VALUE: str = "up"
DOWN_SERVICE_VALUE: str = "down"

def all_services_are_up(services: list[str]) -> bool:
    return all(service == UP_SERVICE_VALUE for service in services)

def ping_service(ping: Callable[[], None]) -> str:
    try:
        ping()
        return UP_SERVICE_VALUE
    except Exception:
        return DOWN_SERVICE_VALUE


def health() -> tuple[int, dict[str, str]]:
    """Resume a disponibilidade das dependências sem expor suas exceções."""
    postgres = ping_service(ping_postgres)
    groq = ping_service(ping_groq)

    if all_services_are_up([postgres, groq]):
        return 200, {"status": "ok", "postgres": postgres, "groq": groq}
    return 503, {
        "status": "unavailable",
        "postgres": postgres,
        "groq": groq,
    }
