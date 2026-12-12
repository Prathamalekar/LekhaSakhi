"""identity: who is asking (current), people and roles (roles), passkeys and signatures
(passkeys), phones and sign-in tokens (devices, sessions), consent, voice-line PINs (pins),
voice match (voice), the Aadhaar check (aadhaar) and lost-phone recovery (recovery).

A phone signs in with its own device key; without a token the local development user answers
while DEV_SIGN_IN is on. Only passkeys sign: office bearers', and the CRP's for a lost phone.
A voice match or a PIN never approves anything.
"""

from .current import DEV_PERSON, Person, current_person

__all__ = ["DEV_PERSON", "Person", "current_person"]
