"""identity: who is asking (current), people and roles (roles), passkeys and signatures (passkeys).

The group phone still runs as the local development user (current.DEV_PERSON); passkey sign-in
with device-bound sessions comes with the offline Android app. Signing is already real: only an
office bearer's passkey can sign a proposal or a meeting.
"""

from .current import DEV_PERSON, Person, current_person

__all__ = ["DEV_PERSON", "Person", "current_person"]
