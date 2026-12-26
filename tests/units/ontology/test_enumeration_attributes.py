"""Enumeration attributes: a data property limited to a fixed list of values."""

from unittest.mock import MagicMock

import pytest
from rdflib import BNode, Graph, Literal
from rdflib.collection import Collection
from rdflib.namespace import OWL, RDF, RDFS, XSD

from back.core.errors import ValidationError
from back.core.w3c.owl.OntologyGenerator import OntologyGenerator
from back.core.w3c.owl.OntologyParser import OntologyParser
from back.core.w3c.shacl.SHACLService import SHACLService
from back.objects.ontology.ClassModel import ClassModel
from back.objects.ontology.Editor import Editor

pytestmark = pytest.mark.unit

BASE = "http://example.org/o#"

STATUS = [
    {"value": "open", "label": "Open", "definition": "Not yet handled"},
    {"value": "closed", "notation": "C"},
]


def _attr(name="status", values=STATUS, datatype=None):
    attr = {"name": name, "localName": name}
    if values is not None:
        attr["enumValues"] = values
    if datatype:
        attr["baseDatatype"] = datatype
    return attr


def _classes(*attrs):
    return [{"name": "Ticket", "uri": BASE + "Ticket", "dataProperties": list(attrs)}]


def _turtle(classes, properties=None):
    return OntologyGenerator(
        base_uri=BASE,
        ontology_name="o",
        classes=classes,
        properties=properties or [],
    ).generate()


def _parsed_attr(turtle, cls="Ticket", name="status"):
    parsed = {c["name"]: c for c in OntologyParser(turtle).get_classes()}
    return {a["name"]: a for a in parsed[cls]["dataProperties"]}[name]


def _ranges(turtle):
    g = Graph().parse(data=turtle, format="turtle")
    prop = next(g.subjects(RDF.type, OWL.DatatypeProperty))
    return g, list(g.objects(prop, RDFS.range))


class TestOwlOutput:
    def test_range_is_an_anonymous_datatype_listing_the_values(self):
        g, ranges = _ranges(_turtle(_classes(_attr())))

        assert len(ranges) == 1 and isinstance(ranges[0], BNode)
        assert (ranges[0], RDF.type, RDFS.Datatype) in g
        head = g.value(ranges[0], OWL.oneOf)
        assert list(Collection(g, head)) == [Literal("open"), Literal("closed")]

    def test_values_are_typed_with_the_base_datatype(self):
        attr = _attr(values=[{"value": "1"}, {"value": "2"}], datatype="xsd:integer")

        g, ranges = _ranges(_turtle(_classes(attr)))

        head = g.value(ranges[0], OWL.oneOf)
        assert {m.datatype for m in Collection(g, head)} == {XSD.integer}

    def test_attribute_without_values_keeps_its_datatype_range(self):
        _, ranges = _ranges(_turtle(_classes(_attr(values=None))))

        assert ranges == [XSD.string]


class TestRoundTrip:
    def test_values_labels_and_definitions_survive(self):
        attr = _parsed_attr(_turtle(_classes(_attr())))

        assert attr["enumValues"] == STATUS
        assert attr["baseDatatype"] == "xsd:string"

    def test_base_datatype_survives(self):
        source = _attr(values=[{"value": "1"}], datatype="xsd:integer")

        attr = _parsed_attr(_turtle(_classes(source)))

        assert attr["baseDatatype"] == "xsd:integer"

    def test_mirrored_datatype_property_does_not_add_a_second_range(self):
        mirror = {
            "name": "status",
            "type": "DatatypeProperty",
            "domain": "Ticket",
            "range": "xsd:string",
        }

        turtle = _turtle(_classes(_attr()), [mirror])

        _, ranges = _ranges(turtle)
        assert len(ranges) == 1 and isinstance(ranges[0], BNode)

    def test_plain_attribute_gets_no_enumeration_keys(self):
        attr = _parsed_attr(_turtle(_classes(_attr(values=None))))

        assert "enumValues" not in attr and "baseDatatype" not in attr

    def test_property_list_reports_the_base_datatype_as_range(self):
        props = OntologyParser(_turtle(_classes(_attr()))).get_properties()

        assert [p["range"] for p in props] == ["string"]

    def test_enumeration_is_not_read_as_a_class_axiom(self):
        axioms = OntologyParser(_turtle(_classes(_attr()))).get_axioms()

        assert [a for a in axioms if a["type"] == "oneOf"] == []

    def test_subclass_inherits_the_values(self):
        classes = _classes(_attr()) + [
            {"name": "Bug", "uri": BASE + "Bug", "parent": "Ticket"}
        ]

        attr = _parsed_attr(_turtle(classes), cls="Bug")

        assert attr["enumValues"] == STATUS


class TestModel:
    def test_attribute_synced_from_properties_keeps_the_values(self):
        config = {
            "classes": [{"name": "Ticket"}],
            "properties": [{**_attr(), "type": "DatatypeProperty", "domain": "Ticket"}],
        }

        ClassModel.sync_class_data_properties(config)

        assert config["classes"][0]["dataProperties"][0]["enumValues"] == STATUS

    @pytest.mark.parametrize(
        "values",
        [[{"value": ""}], [{"value": "a"}, {"value": "a"}], [{"label": "no value"}]],
    )
    def test_editor_rejects_empty_or_duplicate_values(self, values):
        session = MagicMock()
        session.get_classes.return_value = []

        with pytest.raises(ValidationError, match="status"):
            Editor(session).add_class(_classes(_attr(values=values))[0])

    def test_editor_save_rejects_bad_values_before_writing(self):
        session = MagicMock()
        session.get_classes.return_value = []
        session.get_properties.return_value = []

        with pytest.raises(ValidationError):
            Editor(session).save_ontology_config_from_editor(
                {"classes": _classes(_attr(values=[{"value": " "}]))}
            )

        session.save.assert_not_called()

    def test_classes_sharing_an_attribute_must_agree_on_its_values(self):
        session = MagicMock()
        session.get_classes.return_value = []
        session.get_properties.return_value = []
        classes = _classes(_attr()) + [
            {"name": "Order", "dataProperties": [_attr(values=[{"value": "paid"}])]}
        ]

        with pytest.raises(ValidationError, match="status"):
            Editor(session).save_ontology_config_from_editor({"classes": classes})


class TestSuggestedRule:
    def test_one_allowed_values_rule_per_enumeration(self):
        shapes = SHACLService.suggest_from_ontology(
            _classes(_attr(), _attr("title", values=None)), [], BASE
        )

        rules = [s for s in shapes if s["shacl_type"] == "sh:in"]
        assert [r["property_path"] for r in rules] == ["status"]
        assert rules[0]["parameters"] == {"sh:in": ["open", "closed"]}
        assert rules[0]["category"] == "conformance"
