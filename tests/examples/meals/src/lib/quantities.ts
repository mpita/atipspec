import type { Ingredient, Unit } from "../types"
import same from "./units.json"

/** REQ-1: each thing once, with all that is needed. */
export function addUp(ingredients: Ingredient[]): Ingredient[] {
  const sums = new Map<string, Ingredient>()
  for (const { name, amount, unit } of ingredients) {
    const { to, times } = (same as Record<string, { to: Unit; times: number }>)[unit] ?? { to: unit, times: 1 }
    const before = sums.get(name + to)?.amount ?? 0
    sums.set(name + to, { name, amount: before + amount * times, unit: to })
  }
  return [...sums.values()]
}
