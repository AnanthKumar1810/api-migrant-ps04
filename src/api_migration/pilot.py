"""Explicit self-reported pilot observations; never invents human participation."""
import re
from pathlib import Path
from .jsonio import ContractError, read_json
from .migration_files import write_json
from .review_archive import validate_review

FIELDS = {'schema_version', 'participant_alias', 'consent_recorded', 'review_archive_sha256',
          'task_completed', 'elapsed_seconds', 'corrections', 'clarity_rating', 'failure_categories'}
CATEGORIES = {'setup', 'analysis', 'mapping', 'candidate', 'verification', 'export', 'recovery', 'other'}


def validate_observation(value):
    if not isinstance(value, dict) or set(value) != FIELDS or value['schema_version'] != '0.8':
        raise ContractError('Invalid pilot observation fields')
    if not isinstance(value['participant_alias'], str) or not re.fullmatch(r'engineer-[a-z0-9-]{1,40}', value['participant_alias']):
        raise ContractError('Use a pseudonymous engineer- alias')
    if value['consent_recorded'] is not True or type(value['task_completed']) is not bool:
        raise ContractError('Recorded consent and explicit task completion are required')
    archive_hash=value['review_archive_sha256']
    if not (archive_hash is None and value['task_completed'] is False) and (not isinstance(archive_hash,str) or not re.fullmatch('[0-9a-f]{64}',archive_hash)):
        raise ContractError('Pilot observation must identify exact review export bytes')
    for field, low, high in [('elapsed_seconds', 1, 86400), ('corrections', 0, 1000), ('clarity_rating', 1, 5)]:
        if type(value[field]) is not int or not low <= value[field] <= high:
            raise ContractError('Invalid pilot measure: '+field)
    categories = value['failure_categories']
    if not isinstance(categories, list) or any(not isinstance(x, str) or x not in CATEGORIES for x in categories) or len(categories) != len(set(categories)):
        raise ContractError('Invalid pilot failure categories')
    return value


def record(observation, review_archive, output):
    value = validate_observation(observation)
    if review_archive is None:
        if value['task_completed'] or value['review_archive_sha256'] is not None:
            raise ContractError('A completed pilot task requires its exact verified review export')
    else:
        gate = validate_review(review_archive)
        if value['review_archive_sha256'] != gate['archive_sha256']:
            raise ContractError('Pilot record refers to different review export bytes')
    write_json(Path(output), value)
    return {'recorded': True, 'origin': 'self_reported_by_operator',
        'note': 'Archive integrity is checked; human identity, consent and reported timing are not independently authenticated.'}


def aggregate(paths):
    values = [validate_observation(read_json(Path(path), max_bytes=16384)) for path in paths]
    keys = [(v['participant_alias'], v['review_archive_sha256']) for v in values]
    if len(set(keys)) != len(keys):
        raise ContractError('Duplicate participant/run pilot observation')
    aliases = {v['participant_alias'] for v in values}
    return {'schema_version': '0.8', 'status': 'NOT_STARTED' if not values else 'SELF_REPORTED_OBSERVATIONS',
        'observations': len(values), 'distinct_participant_aliases': len(aliases),
        'completed_tasks': sum(v['task_completed'] for v in values),
        'completion_rate': sum(v['task_completed'] for v in values)/len(values) if values else None,
        'mean_elapsed_seconds': sum(v['elapsed_seconds'] for v in values)/len(values) if values else None,
        'total_corrections': sum(v['corrections'] for v in values),
        'mean_clarity_rating': sum(v['clarity_rating'] for v in values)/len(values) if values else None,
        'failure_categories': {name: sum(name in v['failure_categories'] for v in values) for name in sorted(CATEGORIES)},
        'limits': 'Self-reported convenience sample; aliases are not independently verified engineers. No pilot participants are implied by an empty report.'}
