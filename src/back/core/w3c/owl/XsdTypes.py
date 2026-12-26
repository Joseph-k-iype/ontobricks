"""Friendly type names used by the ontology model, mapped to XSD datatypes."""

from rdflib import URIRef
from rdflib.namespace import XSD


class XsdTypes:
    """Convert type names such as ``integer`` or ``xsd:date`` to XSD URIs."""

    _BY_NAME = {
        "string": XSD.string,
        "text": XSD.string,
        "integer": XSD.integer,
        "int": XSD.integer,
        "number": XSD.decimal,
        "decimal": XSD.decimal,
        "float": XSD.float,
        "double": XSD.double,
        "boolean": XSD.boolean,
        "bool": XSD.boolean,
        "date": XSD.date,
        "datetime": XSD.dateTime,
        "time": XSD.time,
        "uri": XSD.anyURI,
        "url": XSD.anyURI,
        "anyuri": XSD.anyURI,
    }

    @staticmethod
    def uri(type_name: str) -> URIRef:
        """XSD URI for *type_name*; unknown names are strings."""
        name = type_name.lower().removeprefix("xsd:")
        return XsdTypes._BY_NAME.get(name, XSD.string)

    @staticmethod
    def curie(datatype: URIRef) -> str:
        """``xsd:<local name>`` for an XSD datatype URI."""
        return f"xsd:{str(datatype).rsplit('#', 1)[-1]}"
