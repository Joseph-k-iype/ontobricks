"""Constraints on which values a property may take: ``sh:hasValue``, ``sh:in``.

Values are compared as strings, which is what the triple store holds.
"""

from typing import Callable, Dict, List, Optional, Tuple

from rdflib import Graph
from rdflib.term import Node

from back.core.graphdb.constants import RDF_TYPE
from back.core.w3c.owl.EnumerationRange import EnumerationRange
from back.core.w3c.shacl.constants import SH


class ValueConstraints:
    """Parse and evaluate value constraints for the SHACL parser and service."""

    TYPES = ("sh:hasValue", "sh:in")

    @staticmethod
    def allowed(params: Dict) -> List[str]:
        """The ``sh:in`` list as strings."""
        values = (params or {}).get("sh:in", [])
        if not isinstance(values, list):
            values = [values]
        return [str(v) for v in values]

    @staticmethod
    def suggestion(
        cls_name: str, cls_uri: str, prop_name: str, prop_uri: str, attribute: Dict
    ) -> Optional[Dict]:
        """``create_shape`` arguments for an enumeration attribute, else ``None``."""
        values = EnumerationRange.values(attribute)
        if not values or not cls_name or not prop_name:
            return None
        return {
            "category": "conformance",
            "target_class": cls_name,
            "target_class_uri": cls_uri,
            "property_path": prop_name,
            "property_uri": prop_uri,
            "shacl_type": "sh:in",
            "parameters": {"sh:in": values},
            "message": f"{cls_name}.{prop_name} must be one of: {', '.join(values)}",
        }

    @staticmethod
    def split(
        g: Graph, property_shape: Node, kind: str, category: str, params: Dict
    ) -> List[Tuple[str, str, Dict]]:
        """Give ``sh:in`` a constraint of its own, beside any others.

        Each engine runs one check per shape, so sharing a shape with another
        constraint would leave one of the two unchecked.

        Args:
            g: Graph holding the property shape.
            property_shape: The ``sh:property`` node.
            kind: ``shacl_type`` of the other constraints.
            category: Quality category of the other constraints.
            params: Parameters of the other constraints.

        Returns:
            ``(shacl_type, category, parameters)`` per shape to create.
        """
        head = next(g.objects(property_shape, SH["in"]), None)
        if head is None:
            return [(kind, category, params)]
        allowed = ("sh:in", "conformance", {"sh:in": [str(v) for v in g.items(head)]})
        return [(kind, category, params), allowed] if params else [allowed]

    @staticmethod
    def sql(
        shacl_type: str,
        params: Dict,
        cls_uri: str,
        prop_uri: str,
        table: str,
        esc: Callable[[str], str],
    ) -> Optional[str]:
        """Violation query, or ``None`` when there is nothing to check."""
        if not cls_uri or not prop_uri:
            return None

        if shacl_type == "sh:in":
            allowed = ValueConstraints.allowed(params)
            if not allowed:
                return None
            literals = ", ".join(f"'{esc(v)}'" for v in allowed)
            return (
                f"SELECT t1.subject AS s, t2.object AS val\n"
                f"FROM {table} t1\n"
                f"JOIN {table} t2 ON t1.subject = t2.subject "
                f"AND t2.predicate = '{esc(prop_uri)}'\n"
                f"WHERE t1.predicate = '{RDF_TYPE}' AND t1.object = '{esc(cls_uri)}'\n"
                f"  AND t2.object NOT IN ({literals})"
            )

        val = str(params.get("sh:hasValue", ""))
        if not val:
            return None
        return (
            f"SELECT t1.subject AS s\n"
            f"FROM {table} t1\n"
            f"LEFT JOIN {table} t2 ON t1.subject = t2.subject "
            f"AND t2.predicate = '{esc(prop_uri)}' AND t2.object = '{esc(val)}'\n"
            f"WHERE t1.predicate = '{RDF_TYPE}' AND t1.object = '{esc(cls_uri)}'\n"
            f"  AND t2.subject IS NULL"
        )

    @staticmethod
    def violations(
        shacl_type: str,
        params: Dict,
        instances: set,
        values_by_subject: Dict[str, List[str]],
    ) -> List[Dict[str, str]]:
        """Evaluate the constraint in memory over the target class instances."""
        if shacl_type == "sh:in":
            allowed = set(ValueConstraints.allowed(params))
            if not allowed:
                return []
            return [
                {"s": s, "val": val}
                for s in instances
                for val in values_by_subject.get(s, [])
                if val not in allowed
            ]

        expected = str(params.get("sh:hasValue", ""))
        if not expected:
            return []
        return [
            {"s": s} for s in instances if expected not in values_by_subject.get(s, [])
        ]
