import { expect, it } from "vitest"

import { addUp } from "./quantities"

it("adds up what repeats", () => {
  const onions = { name: "onions", amount: 2, unit: "piece" as const }
  expect(addUp([onions, { ...onions, amount: 1 }])).toEqual([{ ...onions, amount: 3 }])
})
