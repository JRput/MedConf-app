from extractors.rcseng_courses import _is_site_test_page


def test_site_test_page_is_skipped():
    assert _is_site_test_page("test-courseweb-functionality-test")
    assert _is_site_test_page("web-functionality-test")


def test_real_courses_are_not_skipped():
    for slug in ("basic-surgical-skills", "care-of-the-critically-ill-surgical-patient-ccrisp",
                 "teaching-and-assessing-skills", "advanced-trauma-life-support-atls", "contest-preparation"):
        assert not _is_site_test_page(slug), slug
