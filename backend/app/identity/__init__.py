"""Who is making a request. Today only a local development user; passkeys come in the next stage."""

from .current import DEV_PERSON, Person, current_person

__all__ = ["DEV_PERSON", "Person", "current_person"]
