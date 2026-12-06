"""Records and exact-report validation for reviewed migration mappings.

These checks validate format and report identity, not reviewer authentication,
mapping/usage relationships, current repository state, or patch correctness.
"""

import re
from dataclasses import dataclass

from .contracts import validate
from .jsonio import ContractError, digest, loads


@dataclass(frozen=True)
class MappingApproval:
    analysis_sha256: str
    mapping_id: str
    usage_id: str

    def __post_init__(self):
        patterns = {
            "analysis_sha256": r"[0-9a-f]{64}",
            "mapping_id": r"mapping-[0-9a-f]{20}",
            "usage_id": r"usage-[0-9a-f]{20}",
        }
        for field_name, pattern in patterns.items():
            value = getattr(self, field_name)
            if not isinstance(value, str) or not re.fullmatch(pattern, value):
                raise ContractError(f"Invalid approval field: {field_name}")


def load_reviewed_report(report_bytes: bytes, approval: MappingApproval) -> dict:
    if not isinstance(report_bytes, bytes):
        raise ContractError("Report must be supplied as bytes")
    if len(report_bytes) > 16 * 1024 * 1024:
        raise ContractError("Analysis report exceeds 16 MiB")
    if digest(report_bytes) != approval.analysis_sha256:
        raise ContractError("Analysis report differs from approved report")
    try:
        report = loads(report_bytes.decode("utf-8"))
    except UnicodeDecodeError as error:
        raise ContractError("Analysis report must be UTF-8") from error
    validate(report, "analysis")
    return report


def find_unique_record(records, record_id, label):
    matches = [record for record in records if record['id']==record_id]
    if len(matches)!=1:
        raise ContractError(f'Expected exactly one {label} matching the approved ID')
    return matches[0]


def select_approved_records(report, approval):
    mapping = find_unique_record(report['mapping_candidates'],approval.mapping_id,'mapping')
    usage = find_unique_record(report['usages'],approval.usage_id,'usage')
    if mapping['kind']!='request_field' or mapping['area']!='request' or mapping['ambiguous']:
        raise ContractError('Only unambiguous request-field mappings are supported')
    if usage['kind']!='request_field' or usage['certainty']!='confirmed':
        raise ContractError('A confirmed request-field usage is required')
    if usage['operation']!=mapping['old_operation']:
        raise ContractError('Mapping and usage operation mismatch')
    return mapping,usage


def validate_rename_changes(report, mapping, usage):
    old,new = mapping['old_field'],mapping['new_field']
    if len(old)!=1 or len(new)!=1 or not old[0] or not new[0] or old==new:
        raise ContractError('Only nonempty top-level renames are supported')
    ids = mapping['change_ids']
    if len(ids)!=2 or len(set(ids))!=2:
        raise ContractError('Rename requires two distinct changes')
    changes = [find_unique_record(report['changes'],key,'change') for key in ids]
    kinds = {change['kind']:change for change in changes}
    if set(kinds)!={'request_field_removed','request_field_added'}:
        raise ContractError('Rename requires a removed and an added request field')
    removed,added = kinds['request_field_removed'],kinds['request_field_added']
    for change in changes:
        if change['area']!='request' or change['old_operation']!=mapping['old_operation'] or change['new_operation']!=mapping['new_operation']:
            raise ContractError('Rename change context mismatch')
    if removed['old_field']!=old or added['new_field']!=new or removed['old_pointer']!=mapping['old_pointer'] or added['new_pointer']!=mapping['new_pointer']:
        raise ContractError('Rename field or pointer mismatch')
    if removed['old_schema']!=added['new_schema']:
        raise ContractError('Schema changes require separate review')
    if usage['change_ids']!=[removed['id']]:
        raise ContractError('Usage must reference only the removed field')
    return old[0],new[0]
