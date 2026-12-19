"""Phase 5 business services, backed by repositories and format adapters."""
from datetime import date

from adapters.csv_adapter import CSVAdapter
from repositories.bonus_repository import bonus_repository


class BonusError(ValueError):
    """A user-correctable error in a Phase 5 workflow."""


def csv_cell(value):
    return CSVAdapter.safe_cell(value)


def csv_text(headers, rows):
    return CSVAdapter.encode(headers, rows)


def import_roster(course_id, raw, actor_id):
    try:
        headers, rows = CSVAdapter.parse_roster(raw)
        return bonus_repository.import_roster(course_id, headers, rows, actor_id)
    except ValueError as exc:
        raise BonusError(str(exc)) from exc


def roster_csv(course_id):
    rows = bonus_repository.roster_rows(course_id)
    return CSVAdapter.encode(
        ['email', 'full_name', 'status', 'joined_at'],
        ([row[key] for key in ('email', 'full_name', 'status', 'joined_at')] for row in rows),
    )


def copy_question(question_id, target_course_id, actor_id):
    try:
        return bonus_repository.copy_question(question_id, target_course_id, actor_id)
    except ValueError as exc:
        raise BonusError(str(exc)) from exc


def clone_quiz(quiz_id, title, actor_id):
    try:
        return bonus_repository.clone_quiz(quiz_id, title, actor_id)
    except ValueError as exc:
        raise BonusError(str(exc)) from exc


def _validated_audit_filters(filters):
    normalized = dict(filters)
    for key in ('start', 'end'):
        if normalized.get(key):
            try:
                normalized[key] = date.fromisoformat(normalized[key]).isoformat()
            except ValueError as exc:
                raise BonusError('Use valid dates (YYYY-MM-DD).') from exc
    if normalized.get('start') and normalized.get('end') and normalized['start'] > normalized['end']:
        raise BonusError('Start date must precede end date.')
    if normalized.get('actor_id'):
        try:
            normalized['actor_id'] = int(normalized['actor_id'])
        except ValueError as exc:
            raise BonusError('Invalid actor ID.') from exc
        if normalized['actor_id'] < 1:
            raise BonusError('Invalid actor ID.')
    return normalized


def audit_rows(course_id, filters):
    return bonus_repository.audit_rows(course_id, _validated_audit_filters(filters))


def audit_csv(rows):
    keys = ('id', 'actor_id', 'actor_name', 'action', 'target', 'detail', 'created_at')
    return CSVAdapter.encode(keys, ([row[key] for key in keys] for row in rows))
