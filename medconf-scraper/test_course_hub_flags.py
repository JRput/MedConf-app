"""Course-hub audit (reports/course_hub_audit.md): extractors whose listing shells carry no
change-visible date must opt into nightly re-detail."""
import pytest

from extractors import EXTRACTOR_REGISTRY

# source id -> reason is in reports/course_hub_audit.md
AFFECTED = [5, 6, 7, 8, 9, 10, 22, 24, 25, 28]


@pytest.mark.parametrize("source_id", AFFECTED)
def test_always_redetail_set(source_id):
    assert EXTRACTOR_REGISTRY[source_id].ALWAYS_REDETAIL is True


@pytest.mark.parametrize("source_id", [34, 44, 45, 71, 76, 82, 83, 155])
def test_dated_shell_sources_not_opted_in(source_id):
    # Their shells carry a changing start_date, so the listing hash already moves.
    assert getattr(EXTRACTOR_REGISTRY[source_id], "ALWAYS_REDETAIL", False) is not True
