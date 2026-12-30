const test = require("node:test");
const assert = require("node:assert/strict");
const { readTargets, buildAIContext } = require("./logic.js");

test("blank targets are not compared", () => {
  assert.deepEqual(readTargets([["stock", ""], ["gold", " "]]), {});
});

test("targets must be valid and add up to 100", () => {
  assert.deepEqual(readTargets([["stock", "60"], ["gold", "40"], ["liquid_fund", ""]]), { stock: 60, gold: 40, liquid_fund: 0 });
  assert.deepEqual(readTargets([["a", "33.3"], ["b", "33.3"], ["c", "33.4"]]), { a: 33.3, b: 33.3, c: 33.4 });
  assert.throws(() => readTargets([["stock", "60"], ["gold", "30"]]), /add up to 90%/);
  assert.throws(() => readTargets([["stock", "-5"], ["gold", "105"]]), /from 0 to 100/);
});

test("a large portfolio is cut to the most serious findings and largest holdings", () => {
  const findings = Array.from({ length: 125 }, (_, index) => ({ title: `F${index}`, severity: index === 124 ? "high" : "informational" }));
  const holdings = Array.from({ length: 250 }, (_, index) => ({ current_value: index }));
  const diagnosis = { portfolio: { totals: {}, holdings }, health_score: 50, findings };
  const context = buildAIContext(diagnosis, 20);
  assert.equal(context.findings.length, 20);
  assert.equal(context.findings[0].title, "F124");
  assert.equal(context.omitted_findings, 105);
  assert.equal(context.portfolio.holdings.length, 200);
  assert.equal(context.portfolio.holdings[0].current_value, 249);
  assert.equal(context.omitted_holdings, 50);
  assert.equal(diagnosis.findings.length, 125);
});
