(function exposeCsvImporter(global) {
  function parseCsvRecords(text) {
    const rows = [];
    let row = [];
    let value = "";
    let quoted = false;

    for (let index = 0; index < text.length; index += 1) {
      const char = text[index];
      if (char === '"' && quoted && text[index + 1] === '"') {
        value += '"';
        index += 1;
      } else if (char === '"') {
        quoted = !quoted;
      } else if (char === "," && !quoted) {
        row.push(value.trim());
        value = "";
      } else if ((char === "\n" || char === "\r") && !quoted) {
        row.push(value.trim());
        if (row.some((cell) => cell !== "")) rows.push(row);
        row = [];
        value = "";
        if (char === "\r" && text[index + 1] === "\n") index += 1;
      } else {
        value += char;
      }
    }

    if (quoted) throw new Error("CSV contains an unclosed quoted value.");
    row.push(value.trim());
    if (row.some((cell) => cell !== "")) rows.push(row);
    return rows;
  }

  function parsePortfolioCsv(text) {
    const rows = parseCsvRecords(text.replace(/^\uFEFF/, ""));
    if (rows.length < 2) throw new Error("The CSV needs a header and at least one holding row.");
    const headers = rows[0].map((header) => header.toLowerCase());
    const required = ["asset_name", "asset_type", "symbol", "sector", "quantity", "purchase_price", "current_price"];
    const missing = required.filter((header) => !headers.includes(header));
    if (missing.length) throw new Error(`Missing CSV columns: ${missing.join(", ")}.`);
    if (new Set(headers).size !== headers.length) throw new Error("CSV headers must not contain duplicate columns.");

    return rows.slice(1).map((cells, index) => {
      if (cells.length !== headers.length) throw new Error(`Row ${index + 2} has ${cells.length} columns; expected ${headers.length}.`);
      const record = Object.fromEntries(headers.map((header, cellIndex) => [header, cells[cellIndex]]));
      const quantity = Number(record.quantity);
      const purchasePrice = Number(record.purchase_price);
      const currentPrice = Number(record.current_price);
      if (!record.asset_name || !record.asset_type || !record.symbol) throw new Error(`Row ${index + 2} needs an asset name, type, and symbol.`);
      if (!Number.isFinite(quantity) || quantity <= 0) throw new Error(`Row ${index + 2} quantity must be greater than zero.`);
      if (!Number.isFinite(purchasePrice) || purchasePrice < 0) throw new Error(`Row ${index + 2} purchase price cannot be negative.`);
      if (!Number.isFinite(currentPrice) || currentPrice < 0) throw new Error(`Row ${index + 2} current price cannot be negative.`);
      return {
        asset_name: record.asset_name,
        asset_type: record.asset_type,
        symbol: record.symbol,
        sector: record.sector || null,
        quantity,
        purchase_price: purchasePrice,
        current_price: currentPrice,
      };
    });
  }

  global.parsePortfolioCsv = parsePortfolioCsv;
  if (typeof module !== "undefined" && module.exports) module.exports = { parsePortfolioCsv };
})(typeof window === "undefined" ? globalThis : window);
