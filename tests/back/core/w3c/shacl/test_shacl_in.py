"""``sh:in`` (allowed values): import, export and evaluation.

The SQL check is run for real against an in-memory SQLite triple table, so
both engines are held to the same answer on the same data.
"""

from __future__ import annotations

import sqlite3

import pytest
from rdflib import Graph

from back.core.graphdb.constants import RDF_TYPE
from back.core.w3c.shacl.constants import SH
from back.core.w3c.shacl.SHACLService import SHACLService

CLS = "http://test.org/ontology#Order"
PROP = "http://test.org/ontology#status"
#: The triple store writes predicates with ``/`` where the ontology uses ``#``.
PREDICATE = "http://test.org/ontology/status"


def _turtle(constraints: str) -> str:
    return (
        "@prefix sh: <http://www.w3.org/ns/shacl#> .\n"
        "@prefix ex: <http://test.org/ontology#> .\n"
        "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n"
        "ex:OrderShape a sh:NodeShape ;\n"
        "    sh:targetClass ex:Order ;\n"
        f"    sh:property [ sh:path ex:status ; {constraints} ] .\n"
    )


def _import(constraints: str) -> list:
    return SHACLService().import_shapes(_turtle(constraints))


def _shape(values: list) -> dict:
    return {
        "shacl_type": "sh:in",
        "target_class_uri": CLS,
        "property_uri": PROP,
        "parameters": {"sh:in": values},
    }


def _triples(**subjects) -> list:
    """``name=value`` gives a typed Order; ``None`` leaves status unset."""
    triples = []
    for name, value in subjects.items():
        triples.append({"subject": name, "predicate": RDF_TYPE, "object": CLS})
        if value is not None:
            triples.append({"subject": name, "predicate": PREDICATE, "object": value})
    return triples


def _sql_violations(shape: dict, triples: list) -> list:
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE t (subject TEXT, predicate TEXT, object TEXT)")
    db.executemany("INSERT INTO t VALUES (:subject, :predicate, :object)", triples)
    rows = db.execute(SHACLService.shape_to_sql(shape, "t")).fetchall()
    return sorted((s, val) for s, val in rows)


def _memory_violations(shape: dict, triples: list) -> list:
    found = SHACLService.evaluate_shape_in_memory(shape, triples)
    return sorted((v["s"], v["val"]) for v in found)


@pytest.mark.unit
class TestImport:
    def test_values_are_read_in_order(self):
        (shape,) = _import('sh:in ( "open" "closed" )')
        assert shape["shacl_type"] == "sh:in"
        assert shape["category"] == "conformance"
        assert shape["parameters"] == {"sh:in": ["open", "closed"]}

    def test_other_constraints_stay_in_their_own_shape(self):
        shapes = _import('sh:minCount 1 ; sh:in ( "open" "closed" )')
        by_type = {s["shacl_type"]: s for s in shapes}
        assert by_type["sh:minCount"]["parameters"] == {"sh:minCount": 1}
        assert by_type["sh:in"]["parameters"] == {"sh:in": ["open", "closed"]}
        assert by_type["sh:in"]["category"] == "conformance"
        assert len({s["id"] for s in shapes}) == 2

    def test_empty_list_is_kept(self):
        (shape,) = _import("sh:in ()")
        assert shape["shacl_type"] == "sh:in"
        assert shape["parameters"] == {"sh:in": []}


@pytest.mark.unit
class TestExport:
    def test_values_survive_a_round_trip(self):
        service = SHACLService()
        first = service.import_shapes(_turtle('sh:in ( "open" "closed" )'))
        second = service.import_shapes(service.generate_turtle(first))
        assert [s["parameters"] for s in second] == [{"sh:in": ["open", "closed"]}]

    def test_list_is_attached_to_the_property_shape(self):
        turtle = SHACLService().generate_turtle(_import('sh:in ( "open" )'))
        g = Graph().parse(data=turtle, format="turtle")
        ((ps, head),) = list(g.subject_objects(SH["in"]))
        assert (ps, SH.path, None) in g
        assert [str(v) for v in g.items(head)] == ["open"]

    def test_empty_list_survives_a_round_trip(self):
        service = SHACLService()
        second = service.import_shapes(service.generate_turtle(_import("sh:in ()")))
        assert [s["parameters"] for s in second] == [{"sh:in": []}]


@pytest.mark.unit
class TestEvaluation:
    @pytest.mark.parametrize("evaluate", [_sql_violations, _memory_violations])
    def test_only_values_outside_the_list_are_violations(self, evaluate):
        triples = _triples(o1="open", o2="bogus", o3=None, o4="Open")
        assert evaluate(_shape(["open", "closed"]), triples) == [
            ("o2", "bogus"),
            ("o4", "Open"),
        ]

    @pytest.mark.parametrize("evaluate", [_sql_violations, _memory_violations])
    def test_quoted_value_is_matched_literally(self, evaluate):
        triples = _triples(o1="won't fix", o2="wont fix")
        assert evaluate(_shape(["won't fix"]), triples) == [("o2", "wont fix")]

    def test_backslash_is_escaped_for_spark(self):
        sql = SHACLService.shape_to_sql(_shape(["a\\"]), "t")
        assert "'a\\\\'" in sql

    def test_supported_in_memory(self):
        assert SHACLService.supports_in_memory(_shape(["open"]))

    def test_empty_list_is_not_evaluated(self):
        assert SHACLService.shape_to_sql(_shape([]), "t") is None
        assert not SHACLService.supports_in_memory(_shape([]))
