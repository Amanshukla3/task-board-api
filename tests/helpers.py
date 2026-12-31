"""Small helpers that several test files use."""


def made_by(answer):
    """The person who made this row, from an answer of the API."""
    return answer.get("created_and_updated_by") or answer.get("created_by")


def changed_by(answer):
    """The person who changed this row last."""
    return answer.get("created_and_updated_by") or answer.get("updated_by")
