"""Enumeration attributes: a data property limited to a fixed list of values.

In the model an attribute carries ``enumValues``
(``[{value, label?, notation?, definition?}]``) and ``baseDatatype``. In OWL its
range is an anonymous ``rdfs:Datatype`` listing the values with ``owl:oneOf``;
labels, notations and definitions, which that list cannot hold, travel in an
``ontobricks:enumValues`` annotation.
"""

import json
from typing import Any, Callable, Dict, List

from rdflib import BNode, Graph, Literal, URIRef
from rdflib.collection import Collection
from rdflib.namespace import OWL, RDF, RDFS, XSD
from rdflib.term import Node

from back.core.errors import ValidationError
from back.core.w3c.owl.XsdTypes import XsdTypes
from shared.config.constants import ONTOBRICKS_NS


class EnumerationRange:
    """Validate, write and read the allowed values of a data property."""

    FIELDS = ("enumValues", "baseDatatype")
    DESCRIPTIONS = ("label", "notation", "definition")

    @staticmethod
    def fields(attribute: Dict) -> Dict:
        """The enumeration keys present on *attribute*, for copying it."""
        return {k: attribute[k] for k in EnumerationRange.FIELDS if k in attribute}

    @staticmethod
    def values(attribute: Any) -> List[str]:
        """Allowed values of an attribute; empty when it is not an enumeration."""
        if not isinstance(attribute, dict):
            return []
        return [str(v.get("value", "")) for v in attribute.get("enumValues") or []]

    @staticmethod
    def validate(classes: List[Dict]) -> None:
        """Reject empty, duplicate or conflicting values.

        Attributes with one name share one OWL property, so two classes cannot
        give it different lists.

        Raises:
            ValidationError: naming the offending attribute.
        """
        seen: Dict[str, List[str]] = {}
        for cls in classes:
            for attribute in cls.get("dataProperties") or []:
                values = EnumerationRange.values(attribute)
                if not values:
                    continue
                name = attribute.get("name") or attribute.get("localName") or ""
                if any(not v.strip() for v in values):
                    raise ValidationError(f"Attribute '{name}' has an empty value")
                if len(set(values)) != len(values):
                    raise ValidationError(f"Attribute '{name}' lists a value twice")
                if seen.setdefault(name, values) != values:
                    raise ValidationError(
                        f"Attribute '{name}' is shared by several classes and "
                        "must list the same values in each"
                    )

    @staticmethod
    def apply(
        graph: Graph,
        classes: List[Dict],
        uri_for: Callable[[str, str], URIRef],
        sanitize: Callable[[str], str],
    ) -> None:
        """Replace the range of every enumeration attribute in *classes*.

        Run after all properties are written, so a mirrored property entry
        cannot add a second range.
        """
        for cls in classes:
            for attribute in cls.get("dataProperties") or []:
                if not EnumerationRange.values(attribute):
                    continue
                if attribute.get("inherited"):
                    continue
                name = attribute.get("name") or attribute.get("localName") or ""
                local = sanitize(name.strip())
                if local:
                    prop = uri_for(local, str(attribute.get("uri", "")))
                    EnumerationRange._write(graph, prop, attribute)

    @staticmethod
    def _write(graph: Graph, prop: URIRef, attribute: Dict) -> None:
        datatype = XsdTypes.uri(attribute.get("baseDatatype") or "string")
        # A plain literal is already an xsd:string.
        literal_type = None if datatype == XSD.string else datatype

        value_range, head = BNode(), BNode()
        graph.remove((prop, RDFS.range, None))
        graph.add((prop, RDFS.range, value_range))
        graph.add((value_range, RDF.type, RDFS.Datatype))
        graph.add((value_range, OWL.oneOf, head))
        Collection(
            graph,
            head,
            [
                Literal(v, datatype=literal_type, normalize=False)
                for v in EnumerationRange.values(attribute)
            ],
        )

        entries = attribute["enumValues"]
        if any(e.get(k) for e in entries for k in EnumerationRange.DESCRIPTIONS):
            graph.add((prop, ONTOBRICKS_NS.enumValues, Literal(json.dumps(entries))))

    @staticmethod
    def read(graph: Graph, prop: Node) -> Dict:
        """``enumValues`` and ``baseDatatype`` of *prop*, or an empty dict."""
        for value_range in graph.objects(prop, RDFS.range):
            head = graph.value(value_range, OWL.oneOf)
            if not isinstance(value_range, BNode) or head is None:
                continue
            members = list(Collection(graph, head))
            if not members:
                continue
            described = EnumerationRange._descriptions(graph, prop)
            return {
                "enumValues": [
                    {"value": str(m), **described.get(str(m), {})} for m in members
                ],
                "baseDatatype": XsdTypes.curie(
                    getattr(members[0], "datatype", None) or XSD.string
                ),
            }
        return {}

    @staticmethod
    def _descriptions(graph: Graph, prop: Node) -> Dict[str, Dict]:
        annotation = graph.value(prop, ONTOBRICKS_NS.enumValues)
        try:
            entries = json.loads(str(annotation)) if annotation else []
            return {
                str(e["value"]): {
                    k: e[k] for k in EnumerationRange.DESCRIPTIONS if e.get(k)
                }
                for e in entries
            }
        except (ValueError, TypeError, KeyError, AttributeError):
            # A hand-edited annotation must not block the import.
            return {}

    @staticmethod
    def plain_range(graph: Graph, value_range: Node) -> Node:
        """The base datatype when *value_range* is an enumeration, else itself."""
        if isinstance(value_range, BNode):
            head = graph.value(value_range, OWL.oneOf)
            if head is not None and (value_range, RDF.type, RDFS.Datatype) in graph:
                first = graph.value(head, RDF.first)
                return getattr(first, "datatype", None) or XSD.string
        return value_range
