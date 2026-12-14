"""Ed25519 keys, mandate signing and verification.

Only the audited ``cryptography`` library is used; this module adds no primitive of its own.
The signature covers ``Mandate.signing_bytes()`` (canonical JSON of the mandate minus its
``signature`` field, fixed by ``contracts.mandate``), and is carried as unpadded base64url.

Simulated keys are derived from a 32-byte seed so a seeded simulation is reproducible; real
deployments use ``generate_keypair()`` (OS randomness).
"""

from __future__ import annotations

import base64
import binascii
import dataclasses
import hashlib
from dataclasses import dataclass

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from contracts.mandate import Mandate, Signature

ALG = "Ed25519"


def b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def b64url_decode(text: str) -> bytes:
    """Decode unpadded base64url; raises ``ValueError`` on malformed input."""
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (binascii.Error, ValueError) as e:
        raise ValueError(f"not base64url: {text[:16]!r}") from e


def key_id_for(public_bytes: bytes) -> str:
    """Stable key id: first 16 hex chars of sha256 over the raw 32-byte public key."""
    return hashlib.sha256(public_bytes).hexdigest()[:16]


@dataclass(frozen=True)
class KeyPair:
    private_key: Ed25519PrivateKey
    public_bytes: bytes
    key_id: str

    def sign(self, data: bytes) -> bytes:
        return self.private_key.sign(data)


def _from_private(priv: Ed25519PrivateKey) -> KeyPair:
    pub = priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return KeyPair(private_key=priv, public_bytes=pub, key_id=key_id_for(pub))


def generate_keypair() -> KeyPair:
    """A fresh key from OS randomness."""
    return _from_private(Ed25519PrivateKey.generate())


def keypair_from_seed(seed: bytes) -> KeyPair:
    """Deterministic key from a 32-byte seed (simulation and tests only)."""
    if len(seed) != 32:
        raise ValueError(f"Ed25519 seed must be 32 bytes, got {len(seed)}")
    return _from_private(Ed25519PrivateKey.from_private_bytes(seed))


def sign_mandate(mandate: Mandate, keypair: KeyPair, *, key_id: str | None = None) -> Mandate:
    """Return ``mandate`` with a fresh Ed25519 signature over its signing bytes.

    ``key_id`` overrides the advertised key id; the simulator uses it to model an attacker who
    signs with their own key while claiming the victim's (verification must then fail).
    """
    value = b64url_encode(keypair.sign(mandate.signing_bytes()))
    sig = Signature(alg=ALG, key_id=key_id or keypair.key_id, value=value)
    return dataclasses.replace(mandate, signature=sig)


def verify_mandate(mandate: Mandate, public_bytes: bytes) -> bool:
    """True iff the mandate's signature is a valid Ed25519 signature by ``public_bytes``.
    Never raises on malformed keys or signatures: those are simply invalid."""
    if mandate.signature.alg != ALG:
        return False
    try:
        sig = b64url_decode(mandate.signature.value)
        if b64url_encode(sig) != mandate.signature.value:
            return False  # non-canonical encoding (e.g. stray padding bits): not the signature
        pub = Ed25519PublicKey.from_public_bytes(public_bytes)
        pub.verify(sig, mandate.signing_bytes())
    except (InvalidSignature, ValueError):
        return False
    return True
