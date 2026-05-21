"""Unit tests for API key generation, hashing, and verification.

These are pure functions — no I/O, no database, no mocks needed.
"""

from dokubase.core.security import (
    extract_prefix,
    generate_api_key,
    hash_api_key,
    verify_api_key,
)


class TestGenerateApiKey:
    def test_format(self):
        key = generate_api_key()
        assert key.startswith("dk_ns_")
        # dk_ns_ (6 chars) + 32 hex chars = 38 total
        assert len(key) == 38

    def test_uniqueness(self):
        keys = {generate_api_key() for _ in range(100)}
        assert len(keys) == 100, "Generated keys must be unique"

    def test_hex_chars_only(self):
        key = generate_api_key()
        hex_part = key[6:]  # strip dk_ns_
        int(hex_part, 16)  # raises ValueError if not hex


class TestHashApiKey:
    def test_deterministic(self):
        key = "dk_ns_abc123"
        assert hash_api_key(key) == hash_api_key(key)

    def test_different_keys_different_hashes(self):
        h1 = hash_api_key("dk_ns_aaa")
        h2 = hash_api_key("dk_ns_bbb")
        assert h1 != h2

    def test_returns_64_char_hex(self):
        h = hash_api_key("dk_ns_test")
        assert len(h) == 64
        int(h, 16)  # valid hex


class TestVerifyApiKey:
    def test_correct_key_returns_true(self):
        key = generate_api_key()
        stored = hash_api_key(key)
        assert verify_api_key(key, stored) is True

    def test_wrong_key_returns_false(self):
        key = generate_api_key()
        stored = hash_api_key(key)
        assert verify_api_key("dk_ns_wrong", stored) is False

    def test_empty_key_returns_false(self):
        stored = hash_api_key("dk_ns_real")
        assert verify_api_key("", stored) is False


class TestExtractPrefix:
    def test_default_length(self):
        key = "dk_ns_abcdef1234567890"
        assert extract_prefix(key) == "dk_ns_abcdef"
        assert len(extract_prefix(key)) == 12

    def test_custom_length(self):
        key = "dk_ns_abcdef"
        assert extract_prefix(key, length=6) == "dk_ns_"

    def test_short_key(self):
        key = "dk"
        assert extract_prefix(key) == "dk"
