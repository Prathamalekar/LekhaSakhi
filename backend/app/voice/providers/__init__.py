"""Speech and language services behind small adapters, so each can be swapped.

Every adapter takes an optional httpx transport (tests pass a fake one) and raises ProviderError
with a kind the caller can act on. None of them stores or logs audio, transcripts or amounts.
"""

from .base import Audio, ProviderError

__all__ = ["Audio", "ProviderError"]
