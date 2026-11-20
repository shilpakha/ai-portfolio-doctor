const test = require("node:test");
const assert = require("node:assert/strict");
const { parsePortfolioCsv } = require("./csv.js");

const header = "asset_name,asset_type,symbol,sector,quantity,purchase_price,current_price";

test("parses quoted commas, escaped quotes, and zero cost basis", () => {
  const holdings = parsePortfolioCsv(
    `\uFEFF${header}\r\n"Acme, Inc. ""Growth""",stock,ACME,Technology,2,0,125.5\r\n`,
  );
  assert.deepEqual(holdings, [{
    asset_name: 'Acme, Inc. "Growth"',
    asset_type: "stock",
    symbol: "ACME",
    sector: "Technology",
    quantity: 2,
    purchase_price: 0,
    current_price: 125.5,
  }]);
});

test("preserves line breaks inside quoted CSV fields", () => {
  const holdings = parsePortfolioCsv(`${header}\n"Acme\nHoldings",stock,ACME,,1,10,12\n`);
  assert.equal(holdings[0].asset_name, "Acme\nHoldings");
  assert.equal(holdings[0].sector, null);
});

test("rejects malformed quotes, duplicate headers, and invalid rows", () => {
  assert.throws(() => parsePortfolioCsv(`${header}\n"broken,stock,ABC,,1,10,11`), /unclosed quoted value/);
  assert.throws(() => parsePortfolioCsv(`${header},quantity\nAcme,stock,ABC,,1,10,11,1`), /duplicate columns/);
  assert.throws(() => parsePortfolioCsv(`${header}\nAcme,stock,ABC,,0,10,11`), /quantity must be greater than zero/);
  assert.throws(() => parsePortfolioCsv("asset_name,asset_type\nAcme,stock"), /Missing CSV columns/);
});
