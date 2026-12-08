"""Every extractor used by a source declares a valid SOURCE_TYPE (Brief F1/F10), and FIELD_POLICY is an
immutable mapping (Brief F3).

The type sets the refresh policy, so a source whose extractor leaves it unset must fail CI rather than
silently get the default. The test resolves the class of EVERY source registered in code
(`extractors.EXTRACTOR_REGISTRY`), the `FallbackExtractor` that `get_extractor` returns for an
unregistered source id, and every concrete BaseExtractor subclass in the package (family bases and
helpers included), and checks the RESOLVED value (inheritance counts).
"""
import importlib
import inspect
import pkgutil
from types import MappingProxyType

import pytest

import extractors
from extractors import EXTRACTOR_REGISTRY, get_extractor
from extractors.base import BaseExtractor
from extractors.fallback import FallbackExtractor

ALLOWED = {"listing", "course_hub", "single_congress", "api_feed"}


def _all_concrete_classes():
    out = {}
    for m in pkgutil.iter_modules(extractors.__path__):
        mod = importlib.import_module(f"extractors.{m.name}")
        for _, c in inspect.getmembers(mod, inspect.isclass):
            if issubclass(c, BaseExtractor) and c is not BaseExtractor and c.__module__ == mod.__name__:
                out[f"{c.__module__}.{c.__name__}"] = c
    return out


def test_registry_is_not_empty():
    assert len(EXTRACTOR_REGISTRY) > 100


@pytest.mark.parametrize("source_id", sorted(EXTRACTOR_REGISTRY))
def test_registered_source_declares_valid_source_type(source_id):
    cls = EXTRACTOR_REGISTRY[source_id]
    assert cls.SOURCE_TYPE in ALLOWED, (
        f"source {source_id}: {cls.__module__}.{cls.__name__} resolves SOURCE_TYPE={cls.SOURCE_TYPE!r}; "
        f"declare one of {sorted(ALLOWED)} in the extractor"
    )


def test_unregistered_source_uses_a_typed_fallback():
    inst = get_extractor({"id": 999999, "source_name": "unregistered"})
    assert isinstance(inst, FallbackExtractor)
    assert inst.SOURCE_TYPE in ALLOWED


def test_every_concrete_extractor_class_declares_valid_source_type():
    bad = {k: c.SOURCE_TYPE for k, c in _all_concrete_classes().items() if c.SOURCE_TYPE not in ALLOWED}
    assert not bad, f"extractor classes without a valid SOURCE_TYPE: {bad}"


def test_every_always_redetail_class_is_course_hub():
    hubs = {k: c.SOURCE_TYPE for k, c in _all_concrete_classes().items() if c.ALWAYS_REDETAIL}
    assert hubs, "no ALWAYS_REDETAIL class found (the scan is broken)"
    assert all(t == "course_hub" for t in hubs.values()), hubs


def test_course_hub_type_implies_always_redetail():
    # the type sets the refresh floor: a course_hub that is not re-read nightly would be a silent loosening
    loose = {k for k, c in _all_concrete_classes().items() if c.SOURCE_TYPE == "course_hub" and not c.ALWAYS_REDETAIL}
    assert not loose, loose


def test_single_congress_family_is_single_congress():
    from extractors.single_congress import SingleCongressExtractor
    wrong = {k: c.SOURCE_TYPE for k, c in _all_concrete_classes().items()
             if issubclass(c, SingleCongressExtractor) and c.SOURCE_TYPE != "single_congress"}
    assert not wrong, wrong


def test_field_policy_default_is_empty_and_immutable():
    assert isinstance(BaseExtractor.FIELD_POLICY, MappingProxyType)
    assert len(BaseExtractor.FIELD_POLICY) == 0
    with pytest.raises(TypeError):
        BaseExtractor.FIELD_POLICY["pricing"] = "x"  # type: ignore[index]


def test_field_policy_is_a_string_mapping_everywhere():
    for k, c in _all_concrete_classes().items():
        assert all(isinstance(a, str) and isinstance(b, str) for a, b in c.FIELD_POLICY.items()), k


def test_resus_refuses_candidate_pricing():
    from extractors.resus import ResusExtractor
    assert ResusExtractor.FIELD_POLICY["pricing"] == "centre_set_no_candidate_fee"
    assert ResusExtractor.SOURCE_TYPE == "course_hub"
