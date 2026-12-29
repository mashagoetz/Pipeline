import re

_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def safe_ident(name: str) -> str:
    """Валидирует и экранирует идентификатор (schema/table)."""
    if not _IDENT_RE.match(name):
        raise ValueError(f"Недопустимое имя идентификатора: {name!r}")
    return f'"{name}"'