---
name: kra-schema-guided-retrieval
description: Use for KRA schema-guided, fact-only Neo4j knowledge retrieval, query planning, entity disambiguation, typed path traversal, and traceable KG triple output.
---

# KRA Schema-Guided Retrieval Skill

Use this skill when retrieving process knowledge from Neo4j.

## Procedure

1. Call `kg_health_check` if the connection state is unknown.
2. Call `kg_schema_peek` to identify legal concept and relation paths.
3. Convert the natural-language knowledge need into a query plan.
4. Call `kg_entity_resolve` to anchor product, assembly, part, step, equipment, parameter, or mating-feature mentions.
5. Prefer specific tools when applicable: product process steps, step context, part-to-process tracing, drawing context, open auxiliary knowledge, and graph statistics.
6. Use `kg_path_query` for typed traversal from anchored entities.
7. Use `kg_read_only_cypher` only when built-in tools cannot express the need.
8. Return only actual graph facts, paths, and source records.

## Tool Routing

- `kg_get_product_process_steps`: product-level Step and PRECEDES/HAS_STEP evidence.
- `kg_get_step_context`: step actions, operated parts, resources, parameters, orientation, and sources.
- `kg_trace_part_to_process`: Part/Assembly to process-step evidence.
- `kg_get_drawing_context`: drawing-derived fixed ontology facts such as `HAS_PARAMETER`, `HAS_MATING_FEATURE`, `FEATURE_MATES_WITH`, `HAS_ORIENTATION`, `HAS_ASSEMBLY_DIRECTION`, `REQUIRES_FIXTURE`, and `HAS_PRECONDITION`.
- `kg_search_open_knowledge`: auxiliary `OpenClaim` evidence for useful notes, technical requirements, and uncertain relations that are not fixed ontology constraints.

## Output Contract

Return `KnowledgeRetrievalResult` with query intent, matched entities, traceable triples, paths, auxiliary_claims, sources, conflicts, and missing_knowledge.

## Boundaries

Never invent missing graph relations, glue amount, torque, press force, welding current, tolerance, inspection threshold, material, or equipment model. Use canonical relation names (`USES_TOOL`, `HAS_PARAMETER`, `HAS_ACTION`, `HAS_FACE`) even when the task uses legacy aliases. Empty retrieval is a valid result and must become a knowledge gap for APO.
