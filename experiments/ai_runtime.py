"""Current campaign selection, transport observation and judge agreement helpers."""
from collections import Counter, defaultdict, deque
from contextlib import contextmanager
from experiments.ai_common import fingerprint
from src.lexical.indexes import VerifiedSession
from src.search.mergelist import search


def observed_search(backend, values, excluded, k=20):
    """Observe raw transport candidates outside the unchanged lexical implementation."""
    trace = {'raw_posting_ids': None, 'raw_digest_candidates': None}
    class RawSession:
        def __init__(self, session):
            self.session = session
        def __getattr__(self, name):
            return getattr(self.session, name)
        def posting_pages(self, term):
            for page in self.session.posting_pages(term):
                trace['raw_posting_ids'] += len(page)
                if term.startswith('sha256:'):
                    trace['raw_digest_candidates'] += len(page)
                yield page
        def named_posting_pages(self, terms):
            for page in self.session.named_posting_pages(terms):
                trace['raw_posting_ids'] += len(page)
                yield page
    class Backend:
        def __getattr__(self, name):
            return getattr(backend, name)

        @contextmanager
        def snapshot(self, metrics):
            with backend.snapshot(metrics) as session:
                if isinstance(session, VerifiedSession):
                    trace.update(raw_posting_ids=0, raw_digest_candidates=0)
                    yield VerifiedSession(RawSession(session.session), session.store,
                                          session.deadline, session.batch_size)
                else:
                    yield session
    result = search(Backend(), values, k, excluded_ids=excluded)
    trace['ranking'] = result.ranking
    return result, trace





def agreement(primary, audit):
    common = sorted(primary.keys() & audit.keys())
    confusion = Counter((primary[p], audit[p]) for p in common)
    exact = sum(primary[p] == audit[p] for p in common) / len(common) if common else None
    a, b = Counter(primary[p] for p in common), Counter(audit[p] for p in common)
    expected = sum(a[label] * b[label] for label in a.keys() | b.keys()) / len(common) ** 2 if common else None
    kappa = (exact - expected) / (1 - expected) if expected is not None and expected < 1 else None
    return {'n': len(common), 'exact_agreement': exact, 'cohen_kappa': kappa,
            'primary_prevalence': dict(a), 'audit_prevalence': dict(b),
            'confusion': [{'primary': x, 'audit': y, 'n': n} for (x, y), n in sorted(confusion.items())]}

