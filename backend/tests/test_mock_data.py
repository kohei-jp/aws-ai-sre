"""docs/03-data-model.md「モックデータ (Step 1)」の受け入れ条件を確かめる。"""

from app.models import AnalysisStatus, Conclusion, EvidenceType, IncidentStatus
from app.repositories.mock import load_mock_incidents


def test_four_mock_incidents_are_valid() -> None:
    assert len(load_mock_incidents()) == 4


def test_mock_data_has_every_status() -> None:
    assert {incident.status for incident in load_mock_incidents()} == set(IncidentStatus)


def test_mock_data_has_the_combinations_in_the_design() -> None:
    combinations = [
        (i.status, i.analysis.status, i.analysis.conclusion) for i in load_mock_incidents()
    ]
    assert sorted(combinations, key=str) == sorted(
        [
            (IncidentStatus.OPEN, AnalysisStatus.SUCCEEDED, Conclusion.IDENTIFIED),
            (IncidentStatus.MITIGATED, AnalysisStatus.FAILED, None),
            (IncidentStatus.RESOLVED, AnalysisStatus.SUCCEEDED, Conclusion.INCONCLUSIVE),
            (IncidentStatus.OPEN, AnalysisStatus.PENDING, None),
        ],
        key=str,
    )


def test_mock_data_has_every_evidence_type() -> None:
    types = {evidence.type for i in load_mock_incidents() for evidence in i.evidence}
    assert types == set(EvidenceType)


def test_mock_timeline_and_actions_are_in_order() -> None:
    """モデルは並び順を検証しないため、データの側で確かめる。"""
    incidents = load_mock_incidents()
    assert incidents
    for incident in incidents:
        times = [event.at for event in incident.timeline]
        priorities = [action.priority for action in incident.analysis.recommended_actions]
        assert times == sorted(times)
        assert priorities == sorted(priorities)
