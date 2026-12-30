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

test("sector choices include the names the shares use, once each", () => {
  const { sectorOptions } = require("./logic.js");
  const options = sectorOptions([
    { asset_type: "stock", sector: "energy" }, { asset_type: "stock", sector: "Space Travel" },
    { asset_type: "stock", sector: null }, { asset_type: "mutual_fund", sector: "Diversified" },
  ]);
  assert.ok(!options.includes("Diversified"));
  assert.equal(options.filter((name) => name.toLowerCase() === "energy").length, 1);
  assert.ok(options.includes("Space Travel") && options.includes("Banking"));
});

test("only shares are listed for sectors, missing ones first and then the largest", () => {
  const { sharesForSectors } = require("./logic.js");
  const share = (asset_name, asset_type, sector, current_price) => ({ asset_name, asset_type, sector, quantity: 1, current_price });
  const list = sharesForSectors([share("A", "stock", "Energy", 90), share("Fund", "mutual_fund", null, 99), share("B", "Stock", " ", 1), share("C", "stock", null, 5)]);
  assert.deepEqual(list.map(({ holding, index }) => [holding.asset_name, index]), [["C", 3], ["B", 2], ["A", 0]]);
});
