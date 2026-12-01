from finish.check import check_sheet
from finish.repository import ProductRepository
from press.impressions import Impression
from workshop_db import transaction
from workshop_http import Problem


def finish_sheet(repository: ProductRepository, sheet_id, snapshot):
    try:
        snapshot_sheet = snapshot['sheet_id']
        status = snapshot['status']
        issue_id = snapshot['issue_id']
        target = tuple(snapshot['target'])
        facts = tuple(Impression.from_document(value) for value in snapshot['impressions'])
    except (KeyError, TypeError, ValueError) as error:
        raise Problem(502, 'invalid_press_snapshot', sheet_id=sheet_id) from error
    if snapshot_sheet != sheet_id or type(issue_id) is not int or issue_id < 1:
        raise Problem(409, 'invalid_impressions', sheet_id=sheet_id)
    if status != 'mounted':
        raise Problem(409, 'sheet_not_mounted', sheet_id=sheet_id)
    inspection = check_sheet(sheet_id, issue_id, target, facts)
    if inspection.status == 'unfinished':
        raise Problem(409, 'unfinished', sheet_id=sheet_id, remaining=list(inspection.remaining))
    if inspection.status != 'complete':
        raise Problem(409, inspection.status, sheet_id=sheet_id)
    with transaction(repository.path, write=True) as connection:
        existing = repository.read_for_sheet(connection, sheet_id)
        if existing is not None:
            return existing, False
        product = repository.archive(connection, sheet_id, issue_id, facts)
        return product, True
