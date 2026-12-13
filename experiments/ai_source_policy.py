"""Eligibility of future query sources; never infer types from sampled examples."""
import re

DEFAULT_POLICY = {'version': 'text-sources-v1', 'minimum_valid_records': 7,
                  'numeric_fraction_exclusive_limit': 0.5,
                  'numeric_population': 'all normalized distinct values'}
NUMBER = r'[+-]?(?:[0-9]+(?:[.,][0-9]+)?|[.,][0-9]+)(?:[eE][+-]?[0-9]+)?%?'


def assess(valid_records, values, policy=None):
    policy = DEFAULT_POLICY | (policy or {})
    values = set(values)
    numeric = sum(re.fullmatch(NUMBER, value) is not None for value in values)
    fraction = numeric/len(values) if values else None
    reasons = []
    if valid_records < policy['minimum_valid_records']:
        reasons.append('too_few_valid_records')
    if fraction is None or fraction >= policy['numeric_fraction_exclusive_limit']:
        reasons.append('numeric_or_empty_source')
    return {'eligible': not reasons, 'reasons': reasons, 'valid_records': valid_records,
            'numeric_distinct_fraction': fraction}
