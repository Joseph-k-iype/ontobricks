"""Data Quality rule form: the ``sh:in`` (allowed values) constraint.

Without its own form option, opening an imported ``sh:in`` rule and saving it
would rewrite it as an empty pattern rule.
"""

from pathlib import Path

import pytest

JS = (
    Path(__file__).resolve().parents[3]
    / "src/front/static/ontology/js/ontology-dataquality.js"
).read_text(encoding="utf-8")

pytestmark = pytest.mark.unit


def test_form_offers_allowed_values():
    assert '<option value="sh:in">' in JS
    assert 'id="dqParamIn"' in JS
    assert "getElementById('dqConformanceInGroup')" in JS


def test_saving_collects_one_value_per_line():
    assert "parameters['sh:in'] = this._allowedValues()" in JS
    assert ".split('\\n')" in JS


def test_editing_restores_the_values():
    assert "params['sh:in'].join('\\n')" in JS


def test_typing_updates_the_message_and_preview():
    assert "'dqParamIn'," in JS


def test_preview_writes_a_turtle_list():
    assert "sh:in ( ${" in JS
