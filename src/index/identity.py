"""Physical immutable index identity checks for the current lexical generation."""
from elasticsearch import Elasticsearch

def client_for(url: str, timeout: float = 30) -> Elasticsearch:
    return Elasticsearch(url, max_retries=0, retry_on_timeout=False, request_timeout=timeout)



def assert_identity(client, identity: dict) -> None:
    settings = client.indices.get_settings(index=identity['index'])
    if set(settings) != {identity['index']}:
        raise ValueError('La ricerca richiede un solo indice fisico verificato.')
    current = settings[identity['index']]['settings']['index']
    if current['uuid'] != identity['uuid'] or current.get('blocks', {}).get('write') != 'true':
        raise ValueError('Indice modificato o non bloccato in scrittura. Avvia una nuova ricerca dopo verifica.')

