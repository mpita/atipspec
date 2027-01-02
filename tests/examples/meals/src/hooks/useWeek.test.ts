import { expect, it, vi } from "vitest"

import { useWeek } from "./useWeek"

vi.mock("../lib/storage", () => ({ load: () => null, save: vi.fn() }))
vi.mock("react", () => ({ useState: (first: () => unknown) => [first(), vi.fn()] }))

it("starts with seven empty dinners", () => {
  expect(useWeek().week.dinners).toEqual(Array(7).fill(null))
})
