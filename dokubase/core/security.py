"""API key generation, hashing, and timing-safe comparison.

Key format:
  - Namespace key : dk_ns_{32 random hex chars}   (40 chars total)
  - Admin key     : dk_admin_{...}                 (set via env var)

Only the SHA-256 hash and an 8-char prefix are stored in the database.
The full key is returned once at creation time and never persisted.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets


def generate_api_key() -> str:
    """Generate a new namespace API key."""
    return f"dk_ns_{secrets.token_hex(16)}"


def hash_api_key(key: str) -> str:
    """One-way SHA-256 hash of the full API key."""
    return hashlib.sha256(key.encode()).hexdigest()


def verify_api_key(candidate: str, stored_hash: str) -> bool:
    """Timing-safe comparison of a candidate key against the stored hash."""
    candidate_hash = hash_api_key(candidate)
    return hmac.compare_digest(candidate_hash, stored_hash)


def extract_prefix(key: str, length: int = 12) -> str:
    """Return the first ``length`` chars for display (e.g. 'dk_ns_a1b2...')."""
    return key[:length]
