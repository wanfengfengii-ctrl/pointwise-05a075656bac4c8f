from dataclasses import dataclass

from catalog.repository import RevisionRepository
from proof.coverage import find_exact_cover
from proof.layout import IssuedLayout, freeze_layout
from proof.repository import IssuedLayoutRepository


@dataclass(frozen=True)
class ProofResult:
    status: str
    layout: IssuedLayout | None = None


def issue_proof(revisions: RevisionRepository, issues: IssuedLayoutRepository, revision_id: int):
    revision = revisions.find_revision(revision_id)
    if revision is None:
        return ProofResult('revision_not_found')
    definition = freeze_layout(revision)
    witness = find_exact_cover(definition.target, definition.plates)
    if witness is None:
        return ProofResult('no_exact_cover')
    return ProofResult('issued', issues.record_issue(definition, witness))
