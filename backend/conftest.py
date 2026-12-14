"""Les sessions de test sont isolées et ne créent aucun modèle sur disque."""
import pytest
from backend.main import jobs, analyses


@pytest.fixture(autouse=True)
def isolated_sessions():
    jobs.clear()
    analyses.clear()
    yield
    jobs.clear()
    analyses.clear()
