"""The Studio entity panel must not drop attribute fields it does not edit."""

from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

JS_DIR = Path(__file__).resolve().parents[3] / "src/front/static/ontology/js"
JS = (JS_DIR / "ontology-shared-panels.js").read_text(encoding="utf-8")


def test_saved_attributes_are_merged_not_rebuilt():
    assert "({ name: a.name.trim(), localName: a.name.trim() })" not in JS


def test_loaded_attributes_keep_their_stored_fields():
    assert ".map(p => ({ name: p.name || p.localName || p }))" not in JS


def test_owl_import_keeps_attribute_fields():
    source = (JS_DIR / "ontology-information.js").read_text(encoding="utf-8")

    assert source.count("merged.push({") == source.count("...attr,") == 2
