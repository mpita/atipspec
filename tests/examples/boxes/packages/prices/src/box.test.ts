import assert from "node:assert/strict"
import test from "node:test"

import { boxPrice } from "./index.js"

test("a small box with one extra", async () => {
  const { VAT } = await import("./vat.js")
  assert.equal(boxPrice({ size: "small", week: { monday: new Date("2026-03-02") }, extras: [300] }), 15 * (100 + VAT))
})
