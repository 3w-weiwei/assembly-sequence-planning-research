const test = require("node:test");
const assert = require("node:assert/strict");

const {
  applyStepSemanticNames,
  decodeStepBuffer,
  extractStepProductStructure,
} = require("../step-parser");

test("decodes GB18030 STEP product names", () => {
  const encodedName = Buffer.from("b9ccb6a8c7afd7f9", "hex");
  assert.equal(decodeStepBuffer(encodedName), "\u56fa\u5b9a\u94b3\u5ea7");
});

test("keeps UTF-8 STEP text unchanged", () => {
  const encodedName = Buffer.from("fixed jaw \u56fa\u5b9a\u94b3\u5ea7", "utf8");
  assert.equal(decodeStepBuffer(encodedName), "fixed jaw \u56fa\u5b9a\u94b3\u5ea7");
});

test("resolves root and occurrence names from the STEP product graph", () => {
  const source = [
    "#1 = PRODUCT ( 'assembly', 'assembly', '', ( #99 ) ) ;",
    "#2 = PRODUCT ( 'fixed jaw', 'fixed jaw', '', ( #99 ) ) ;",
    "#3 = PRODUCT ( 'lead screw', 'lead screw', '', ( #99 ) ) ;",
    "#11 = PRODUCT_DEFINITION_FORMATION_WITH_SPECIFIED_SOURCE ( 'any', '', #1, .NOT_KNOWN. ) ;",
    "#12 = PRODUCT_DEFINITION_FORMATION_WITH_SPECIFIED_SOURCE ( 'any', '', #2, .NOT_KNOWN. ) ;",
    "#13 = PRODUCT_DEFINITION_FORMATION_WITH_SPECIFIED_SOURCE ( 'any', '', #3, .NOT_KNOWN. ) ;",
    "#21 = PRODUCT_DEFINITION ( 'unknown', '', #11, #90 ) ;",
    "#22 = PRODUCT_DEFINITION ( 'unknown', '', #12, #90 ) ;",
    "#23 = PRODUCT_DEFINITION ( 'unknown', '', #13, #90 ) ;",
    "#31 = NEXT_ASSEMBLY_USAGE_OCCURRENCE ( '1', 'fixed jaw', '', #21, #22, $ ) ;",
    "#32 = NEXT_ASSEMBLY_USAGE_OCCURRENCE ( '2', 'lead screw', '', #21, #23, $ ) ;",
  ].join("\n");

  assert.deepEqual(extractStepProductStructure(Buffer.from(source, "utf8")), {
    rootName: "assembly",
    occurrenceNames: ["fixed jaw", "lead screw"],
    encoding: "utf-8",
  });
});

test("applies occurrence names to matching OCCT part nodes", () => {
  const nodes = [
    { id: "node-1", kind: "assembly", name: "garbled-root" },
    { id: "node-2", kind: "part", name: "garbled-a" },
    { id: "node-3", kind: "part", name: "garbled-b" },
  ];

  const result = applyStepSemanticNames(nodes, "node-1", {
    rootName: "assembly",
    occurrenceNames: ["fixed jaw", "lead screw"],
    encoding: "gb18030",
  });

  assert.deepEqual(nodes.map((node) => node.name), [
    "assembly",
    "fixed jaw",
    "lead screw",
  ]);
  assert.deepEqual(result, { appliedCount: 2, targetMode: "parts" });
});
