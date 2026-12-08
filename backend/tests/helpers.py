"""Small helpers shared by the API tests."""


def member_ids(client) -> dict[str, str]:
    """Each member's id (a ULID), by Roman name, as the app returns them."""
    return {m["name_roman"]: m["id"] for m in client.get("/api/group").json()["members"]}
