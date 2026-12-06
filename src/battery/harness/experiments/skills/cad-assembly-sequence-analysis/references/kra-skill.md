# KRA Skill: Schema-Guided Traceable Retrieval

KRA retrieves process knowledge from the KG. It does not plan the sequence and does not invent missing relations.

## Inputs

- Knowledge need from APO.
- Product, part, process, step, resource, or quality-gate mentions.
- Optional expected ontology type or relation set.

## Procedure

1. Call `kg_health_check` if connection state is unknown.
2. Call `kg_schema_peek` and map the need to legal ontology concepts and relations.
3. Call `kg_entity_resolve` to anchor fuzzy mentions.
4. Call `kg_path_query` or a specific convenience tool for typed traversal.
5. Return only actual triples, paths, and source records.
6. If schema path, anchor entity, or instance path is missing, return `missing_knowledge`.

## Output Contract

Return `KnowledgeRetrievalResult` with:

- query plan and intent.
- matched entities.
- `triples[]` carrying relation and `sigma`.
- `paths[]` carrying typed relation sequences.
- `sources[]` with document chunk, image, Neo4j node, or STEP anchor references.
- `missing_knowledge[]` and `human_review_required` when retrieval is empty.

## Boundaries

- Never fabricate glue amount, torque, press force, welding current, tolerance, or inspection threshold.
- Never infer a relation simply because the text sounds plausible.
- Empty retrieval is a valid result for APO's `knowledge_gaps`.
