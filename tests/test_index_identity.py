"""V2 must reject another physical index, mutable data or inexact mappings."""
import json
from unittest.mock import Mock

import pytest

from src.index.identity import assert_identity, client_for


def index_client():
    client = Mock()
    client.indices.get_settings.return_value = {
        'full': {'settings': {'index': {'uuid': 'u', 'blocks': {'write': 'true'}}}}}
    client.indices.get_mapping.return_value = {
        'full': {'mappings': {'properties': {'values': {'type': 'keyword'}}}}}
    return client


def test_physical_immutable_identity_is_required():
    client = index_client()
    identity = {'index': 'full', 'uuid': 'u'}
    assert_identity(client, identity)
    for settings in [
        {'alias': {'settings': {'index': {'uuid': 'u'}}}},
        {'full': {'settings': {'index': {'uuid': 'replaced', 'blocks': {'write': 'true'}}}}},
        {'full': {'settings': {'index': {'uuid': 'u', 'blocks': {'write': 'false'}}}}},
    ]:
        client.indices.get_settings.return_value = settings
        with pytest.raises(ValueError):
            assert_identity(client, identity)




def test_client_never_retries_timeout_implicitly(monkeypatch):
    constructor = Mock()
    monkeypatch.setattr('src.index.identity.Elasticsearch', constructor)
    assert client_for('http://127.0.0.1:9200', 12) is constructor.return_value
    constructor.assert_called_once_with('http://127.0.0.1:9200', max_retries=0,
                                       retry_on_timeout=False, request_timeout=12)
