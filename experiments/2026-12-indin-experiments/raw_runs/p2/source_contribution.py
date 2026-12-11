"""Score two frozen evidence channels against document-defined engineering claims."""

from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO / "src/battery/harness"))
from src.case_study.battery_kg_builder import parse_work_instruction_html


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def source(alias):
    return next((REPO / "results").rglob(f"{alias}_*"))


def artifact(path):
    return {"path": path.relative_to(REPO).as_posix(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def jsonl(path):
    return {index: json.loads(line) for index, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1)
            if line.strip()}


def contacts(alias):
    document = load(source(alias))
    container = document if alias == "V11" else document["contact_pairs"]
    pairs = container["contact_pairs"]
    records = {}
    for index, row in enumerate(pairs):
        key = tuple(sorted((row["part_a"]["id"], row["part_b"]["id"])))
        assert key not in records and key[0] != key[1], key
        events = [{"faces": [face["face_id"], face["other_face_id"]], "relation": face["relation_type"],
                   "reported_distance_mm": face["distance"]} for face in row["top_face_pairs"]]
        records[key] = {"source": alias, "pointer": f"{'/contact_pairs' if alias == 'B05' else ''}/contact_pairs/{index}",
                        "pair_id": row["pair_id"], "endpoint_ids": list(key), "face_candidates": events}
    return records, {"method": container["method"], "unique_instance_pairs": len(records),
                     "face_candidates_in_export": sum(len(item["face_candidates"]) for item in records.values()),
                     "pairs_recording_any_zero_distance": sum(
                         any(face["reported_distance_mm"] == 0 for face in item["face_candidates"])
                         for item in records.values())}


def triple_links(ids, triples):
    result = []
    for item in ids:
        alias, digits = item.split(":")
        row = triples[alias][int(digits)]
        sigma = row["sigma"]
        assert sigma["locator"] and sigma.get("source_type"), item
        locator = sigma["locator"]
        if alias in ("V13", "V14"):
            # Retain the character range while avoiding a host-specific prefix.
            locator = locator.rsplit("\\", 1)[-1]
        result.append({"source": alias, "line": int(digits), "predicate": row.get("relation") or row["predicate_text"],
                       "head": row["head"], "tail": row["tail"], "raw_locator": locator,
                       "source_type": sigma["source_type"], "source_excerpt": sigma.get("text_excerpt") or row.get("evidence_text")})
    return result


def lookup_contacts(requested, index):
    result = []
    for pair in requested:
        key = tuple(sorted(f"node-{number}" for number in pair))
        if key in index:
            result.append(index[key])
    return result


def partition(step, kg):
    if step and kg:
        return "both"
    if step:
        return "step_only"
    if kg:
        return "kg_only"
    return "neither"


def new_record(case, category, identifier, claim, ref, *, step=(), kg=(), geo_mode=None, derived=(), note=None):
    return {"case": case, "category": category, "id": identifier, "claim": claim, "reference": ref,
            "step_direct": list(step), "kg_direct": list(kg), "kg_traceable_derivation": list(derived),
            "partition": partition(step, kg), "geometry_evidence_scope": geo_mode, "qualification": note}


def worksheet(ref, pair_map, triples):
    rows = []
    for category in ("prim", "B_M", "Gamma"):
        for identifier, claim, document, anchor, links in ref["vise"][category]:
            rows.append(new_record("vise", category, identifier, claim, {"document": document, "anchor": anchor},
                                   kg=triple_links(links, triples)))
    for identifier, claim, anchor, expected, links in ref["vise"]["F_adjacency"]:
        rows.append(new_record("vise", "F_adjacency", identifier, claim, {"document": "vise_assembly", "anchor": anchor},
                               step=lookup_contacts(expected, pair_map["vise"]), kg=triple_links(links, triples),
                               geo_mode="archived candidate for at least one independently registered pair"))

    raw_html = REPO / ref["manual_sources"]["battery_instructions"]
    stations = {row.number: row for row in parse_work_instruction_html(raw_html)}
    assert sorted(stations) == ref["battery"]["source_workstation_order"]

    def anchor(number):
        station = stations[number]
        return {"document": "battery_instructions", "anchor": f"table/tbody/tr[{number}]", "row_text": station.description}

    def b_links(number, ids, predicates):
        links = triple_links([f"B13:{line}" for line in ids], triples)
        assert all(item["head"] == f"battery_process_step_{number:02d}" and item["predicate"] in predicates
                   and item["raw_locator"] == anchor(number)["anchor"] for item in links), (number, ids)
        return links

    for number, identifier, claim, phrase, actions, mapped in ref["battery"]["stations"]:
        assert phrase in stations[number].description
        actions = b_links(number, actions, {"HAS_ACTION"})
        mapped = b_links(number, mapped, {"OPERATES_ON"})
        rows.append(new_record("battery", "prim", identifier, claim, anchor(number), kg=actions,
                               note="The text locator establishes the qualifier. B13 shares the P5 stacking action across both types."))
        rows.append(new_record("battery", "B_M", identifier, claim, anchor(number), kg=mapped,
                               note="Scored at named moving-part type level. CAD ID alignment and exact object roles are not independently scored."))
    for identifier, claim, number, expected, links, note in ref["battery"]["F_adjacency"]:
        kg = b_links(number, links, {"HAS_ACTION", "OPERATES_ON"})
        rows.append(new_record("battery", "F_adjacency", identifier, claim, anchor(number),
                               step=lookup_contacts(expected, pair_map["battery"]), kg=kg,
                               geo_mode="archived nearby-interface candidate for a registered pair",
                               note=note))
    for identifier, claim, number, ids in ref["battery"]["Theta"]:
        assert "两端" in stations[number].description
        rows.append(new_record("battery", "Theta", identifier, claim, anchor(number),
                               kg=b_links(number, ids, {"HAS_ACTION", "OPERATES_ON"}),
                               note="Explicit relative position. Signed approach and motion are unspecified."))
    for number in ref["battery"]["Gamma_stations"]:
        for equipment in stations[number].equipment:
            # The denominator comes from source equipment tags. The KG lookup
            # may be empty, but it cannot add a reference item.
            ids = [line for line, record in triples["B13"].items() if record["relation"] == "USES_EQUIPMENT"
                   and record["head"] == f"battery_process_step_{number:02d}"
                   and record["tail_properties"].get("name") == equipment]
            identifier = f"P{number}:{equipment}"
            rows.append(new_record("battery", "Gamma", identifier, equipment, anchor(number),
                                   kg=b_links(number, ids, {"USES_EQUIPMENT"}),
                                   note=ref["battery"]["Gamma_roles"].get(f"{number}:{equipment}")))

    order = ref["battery"]["source_workstation_order"]
    station_edges = {}
    for before, after in zip(order, order[1:]):
        ids = [f"B13:{line}" for line, record in triples["B13"].items() if record["relation"] == "PRECEDES"
               and record["head"] == f"battery_process_step_{before:02d}"
               and record["tail"] == f"battery_process_step_{after:02d}"]
        linked = triple_links(ids, triples)
        assert all(item["raw_locator"] == f"table/tbody/tr[{before}:{after}]" for item in linked)
        station_edges[before, after] = linked
        rows.append(new_record("battery", "workstation_precedence", f"P{before}->P{after}",
                               "Adjacent source workstation precedence", [anchor(before), anchor(after)], kg=linked))

    source_partition = ref["battery"]["source_partition"]
    selected_stations = {int(label.split(".")[0][1:]) for label in source_partition}
    assert set(order) - selected_stations == set(ref["battery"]["non_assembly_workstations"])
    for left, right in zip(source_partition, source_partition[1:]):
        before, after = [int(name.split(".")[0][1:]) for name in (left, right)]
        if before == after:
            assert "依次夹取绝缘板和端板" in stations[before].description
            chain = b_links(before, [27, 99, 100, 101, 102], {"HAS_ACTION", "OPERATES_ON"})
            note = "Intra-workstation precedence derives from the source phrase. B13 records one P5 Step, not a directed edge between its two operations."
        else:
            chain = [evidence for n in range(before, after) for evidence in station_edges[n, n + 1]]
            if not all(station_edges[n, n + 1] for n in range(before, after)):
                chain = []
            note = "Project ordered workstations onto selected assembly operations. Intermediate preparation, inspection and logistics stay in the source chain."
        rows.append(new_record("battery", "assembly_precedence", f"{left}->{right}",
                               "Adjacent operation precedence in the documented assembly projection",
                               [anchor(before), anchor(after)], derived=chain, note=note))
    return rows


def counts(rows, ref):
    result = {}
    for case in ("vise", "battery"):
        result[case] = {}
        for category in ("prim", "B_M", "F_adjacency", "Theta", "Gamma", "workstation_precedence", "assembly_precedence", "signed_approach"):
            sample = [row for row in rows if row["case"] == case and row["category"] == category]
            if not sample:
                reason = ref["unavailable_denominators"][case].get(category,
                         ref["unavailable_denominators"][case].get("Theta"))
                result[case][category] = {"denominator": None, "reason": reason}
                continue
            partitions = Counter(row["partition"] for row in sample)
            denominator = len(sample)
            step = sum(bool(row["step_direct"]) for row in sample)
            kg = sum(bool(row["kg_direct"]) for row in sample)
            projected = sum(bool(row["kg_traceable_derivation"]) for row in sample)
            result[case][category] = {"denominator": denominator, "step_n": step, "step_fraction": step / denominator,
                                      "kg_n": kg, "kg_fraction": kg / denominator,
                                      "kg_derived_n": projected, "kg_derived_fraction": projected / denominator,
                                      **{key: partitions[key] for key in ("step_only", "kg_only", "both", "neither")}}
    return result


def main():
    ref_path = HERE / "reference.json"
    ref = load(ref_path)
    input_paths = [ref_path, *(REPO / item for item in ref["manual_sources"].values())]
    aliases = ("V11", "V12", "V13", "V14", "B05", "B13", "B16", "B26", "V08", "V10")
    input_paths.extend(source(alias) for alias in aliases)
    triples = {alias: jsonl(source(alias)) for alias in ("V12", "V13", "V14", "B13", "B16", "B26")}
    pair_v, vise_stats = contacts("V11")
    pair_b, battery_stats = contacts("B05")
    assert len(pair_v) == 33 and len(pair_b) == 46
    rows = worksheet(ref, {"vise": pair_v, "battery": pair_b}, triples)
    assert len({(row["case"], row["category"], row["id"]) for row in rows}) == len(rows)

    geometry = HERE.parent / "geometry/vise_inventory.json"
    input_paths.append(geometry)
    ref_doc, ref_location, kg_pointer, occurrence, drawing_od = ref["vise"]["dimension_conflict"]
    cylinders = [face for face in load(geometry)[occurrence]["analytic_faces"] if face["type"] == "cylinder"
                 and abs(face["axis_direction"][0]) > 0.999]
    max_radius = max(face["radius_mm"] for face in cylinders)
    datum = {"status": "conflict", "reference": {"document": ref_doc, "anchor": ref_location},
             "kg": {"diameter_mm": drawing_od, "assertion": triple_links([kg_pointer], triples)[0]},
             "step": {"diameter_mm": 2 * max_radius, "occurrence": occurrence,
                      "face_indices": [face["face_index"] for face in cylinders if face["radius_mm"] == max_radius],
                      "geometry": artifact(geometry)}, "counted_in_F_adjacency": False}
    assert abs(datum["step"]["diameter_mm"] - 28) < 1e-6
    report = {"schema_version": "indin/source-contribution-report/v1", "input_files": [artifact(p) for p in input_paths],
              "raw_contact_audit": {"vise": vise_stats, "battery": battery_stats},
              "raw_kg_audit": {alias: {"lines": len(records),
                  "predicate_counts": dict(sorted(Counter(row.get("relation") or row["predicate_text"] for row in records.values()).items()))}
                  for alias, records in triples.items()},
              "counts": counts(rows, ref), "observations": rows, "unresolved_or_conflict": [datum],
              "source_policy": {
                  "step": "Preserve native candidate matching and reported face distances, including nominal gaps. Candidate presence counts only as a candidate adjacency. Static relations do not certify motions or precedence.",
                  "kg": "V12/V13, verified V14 auxiliary text and B13 were eligible for direct non-STEP document and drawing evidence. B16 geometry shares the STEP channel and contributes no independent document support. B26 is document containment, with no counted process or geometry assertion.",
                  "partition": "Both, STEP-only, KG-only and neither partition direct records. Traceable KG projection is separate, even when the direct class is neither.",
                  "reference": "Document-defined item identifiers, pair types or occurrence pairs, workstation-local equipment, and directed adjacency. This is a fixed subset audit, without recall claims for unenumerated operations or true contact pairs.",
              }}
    target = HERE / "source_contribution.json"
    output = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    csv_target = HERE / "source_contribution.csv"
    if "--check" in sys.argv:
        assert load(target) == report
        with csv_target.open(encoding="utf-8", newline="") as stream:
            actual = list(csv.DictReader(stream))
        expected = table(report)
        assert actual == [{key: "" if val is None else str(val) for key, val in row.items()} for row in expected]
        print(f"Verified {len(rows)} fixed reference observations and {len(input_paths)} input hashes")
    else:
        target.write_text(output, encoding="utf-8")
        expected = table(report)
        with csv_target.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(expected[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(expected)


def table(report):
    return [{"case": case, "category": category, **{field: values.get(field) for field in (
        "denominator", "step_n", "step_fraction", "kg_n", "kg_fraction", "step_only", "kg_only", "both", "neither",
        "kg_derived_n", "kg_derived_fraction", "reason")}}
        for case, categories in report["counts"].items() for category, values in categories.items()]


if __name__ == "__main__":
    main()
