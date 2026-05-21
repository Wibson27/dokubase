"""Factory Boy factories for generating test data.

Usage in tests:
    namespace = NamespaceFactory()
    document = DocumentFactory(namespace_id=namespace.id)
"""

from __future__ import annotations

import uuid

import factory

from dokubase.core.security import extract_prefix, generate_api_key, hash_api_key


class NamespaceFactory(factory.Factory):
    class Meta:
        model = dict

    public_id = factory.LazyFunction(uuid.uuid4)
    slug = factory.Sequence(lambda n: f"test-ns-{n}")
    display_name = factory.Sequence(lambda n: f"Test Namespace {n}")


class ApiKeyFactory(factory.Factory):
    class Meta:
        model = dict

    namespace_id = 1
    label = "test"
    rate_limit_rpm = 60

    @factory.lazy_attribute
    def raw_key(self):
        return generate_api_key()

    @factory.lazy_attribute
    def key_hash(self):
        return hash_api_key(self.raw_key)

    @factory.lazy_attribute
    def key_prefix(self):
        return extract_prefix(self.raw_key)


class DocumentFactory(factory.Factory):
    class Meta:
        model = dict

    public_id = factory.LazyFunction(uuid.uuid4)
    namespace_id = 1
    filename = factory.Sequence(lambda n: f"document-{n}.txt")
    mime_type = "text/plain"
    file_size_bytes = 1024
    status = "pending"
    checksum_sha256 = factory.LazyFunction(lambda: uuid.uuid4().hex + uuid.uuid4().hex)
    raw_content = "Sample document content for testing."
    metadata_ = factory.LazyFunction(dict)
