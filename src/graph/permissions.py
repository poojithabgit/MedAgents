"""Component write permission enforcement per docs/04-case-graph.md Section 5."""

from src.common.errors import PermissionDenied

# Actions permitted per component on the Case Graph.
_PERMISSION_MATRIX: dict[str, frozenset[str]] = {
    "ingestion": frozenset(
        {
            "create_case",
            "add_finding",
            "add_concept",
            "add_source",
            "add_evidence",
            "add_edge",
            "add_contradiction",
        }
    ),
    "checkpoint_1": frozenset(
        {
            "confirm_finding",
            "add_evidence",
            "add_edge",
        }
    ),
    "clinician": frozenset(
        {
            "confirm_finding",
            "set_hypothesis_status",
            "add_evidence",
            "add_edge",
        }
    ),
    "imaging": frozenset(
        {
            "add_finding",
            "add_concept",
            "add_source",
            "add_edge",
        }
    ),
    "kb_lookup": frozenset(
        {
            "add_hypothesis",
            "add_evidence",
            "add_edge",
        }
    ),
    "verifiers": frozenset(
        {
            "add_verdict",
            "add_evidence",
            "add_edge",
        }
    ),
    "proposer": frozenset(
        {
            "add_hypothesis",
            "add_claim",
        }
    ),
    "scorer": frozenset(
        {
            "update_scores",
        }
    ),
    "planner": frozenset(
        {
            "add_edge",
        }
    ),
    "orchestrator": frozenset(
        {
            "create_case",
            "add_finding",
            "confirm_finding",
            "add_concept",
            "add_source",
            "add_evidence",
            "add_edge",
            "add_contradiction",
            "add_hypothesis",
            "add_claim",
            "add_verdict",
            "update_scores",
            "set_hypothesis_status",
        }
    ),
}


def check_write_permission(component: str, action: str) -> None:
    """Verify `component` is permitted to execute `action`, raising PermissionDenied otherwise."""
    allowed = _PERMISSION_MATRIX.get(component)
    if allowed is None:
        raise PermissionDenied(f"Unknown Case Graph writer component '{component}'.")
    if action not in allowed:
        raise PermissionDenied(
            f"Component '{component}' is not permitted to perform Case Graph action '{action}'."
        )
