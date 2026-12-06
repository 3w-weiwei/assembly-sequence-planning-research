import unittest

from kg_construct.models import ImageResult
from kg_construct.processors.drawing_kg_builder import DrawingKGBuilder


class DrawingKGBuilderIdentityTests(unittest.TestCase):
    def test_same_name_parts_keep_distinct_bom_part_ids(self):
        image = ImageResult(
            image_path="assembly.png",
            category="assembly_drawing",
            content={
                "fixed_kg": {
                    "entities": [
                        {"type": "Assembly", "name": "机用虎钳", "assembly_id": "A-1"},
                        {"type": "Part", "name": "垫圈", "part_id": "5", "quantity": "1"},
                        {"type": "Part", "name": "垫圈", "part_id": "11", "quantity": "1"},
                    ],
                    "triples": [
                        {
                            "head": {"type": "Assembly", "name": "机用虎钳"},
                            "relation": "HAS_COMPONENT",
                            "tail": {"type": "Part", "name": "垫圈"},
                            "source_span": "BOM: 5",
                        },
                        {
                            "head": {"type": "Assembly", "name": "机用虎钳"},
                            "relation": "HAS_COMPONENT",
                            "tail": {"type": "Part", "name": "垫圈"},
                            "source_span": "BOM: 11",
                        },
                    ],
                }
            },
        )

        triples, _ = DrawingKGBuilder().build_from_image(image)
        component_ids = [
            triple.tail
            for triple in triples
            if triple.relation == "HAS_COMPONENT"
        ]

        self.assertEqual(component_ids, ["5", "11"])

    def test_parameter_and_feature_owner_resolve_by_part_id(self):
        image = ImageResult(
            image_path="small-parts.png",
            category="part_drawing",
            content={
                "fixed_kg": {
                    "entities": [
                        {"type": "Part", "name": "垫圈", "part_id": "5"},
                    ],
                    "parameters": [
                        {
                            "name": "厚度",
                            "value": "4",
                            "unit": "mm",
                            "belongs_to": "5",
                        }
                    ],
                    "mating_features": [
                        {
                            "name": "内孔",
                            "belongs_to_part": "5",
                            "nominal_size": "φ13",
                        }
                    ],
                }
            },
        )

        triples, _ = DrawingKGBuilder().build_from_image(image)
        owner_ids = [
            triple.head
            for triple in triples
            if triple.relation in {"HAS_PARAMETER", "HAS_MATING_FEATURE"}
        ]

        self.assertEqual(owner_ids, ["5", "5"])

    def test_fixed_relation_endpoint_resolves_name_that_is_part_id(self):
        image = ImageResult(
            image_path="small-parts.png",
            category="part_drawing",
            content={
                "fixed_kg": {
                    "entities": [
                        {"type": "Part", "name": "washer", "part_id": "5"},
                        {"type": "Parameter", "name": "thickness", "parameter_id": "P-1"},
                    ],
                    "triples": [
                        {
                            "head": {"type": "Part", "name": "5"},
                            "relation": "HAS_PARAMETER",
                            "tail": {
                                "type": "Parameter",
                                "name": "thickness",
                                "parameter_id": "P-1",
                            },
                            "source_span": "washer 5 thickness 4",
                        }
                    ],
                }
            },
        )

        triples, _ = DrawingKGBuilder().build_from_image(image)
        relation = next(
            triple for triple in triples if triple.relation == "HAS_PARAMETER"
        )

        self.assertEqual(relation.head, "5")
        self.assertEqual(relation.head_properties["name"], "washer")


if __name__ == "__main__":
    unittest.main()
