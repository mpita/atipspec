import assert from "node:assert/strict"
import test from "node:test"

import { deliveryDay, weekOf } from "./week.js"

test("the boxes go out on Thursday", () => {
  assert.equal(deliveryDay(weekOf(new Date("2026-03-03"))).getUTCDay(), 4)
})
