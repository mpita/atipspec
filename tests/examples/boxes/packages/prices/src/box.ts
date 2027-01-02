import type { Week } from "@boxes/dates"

import { withVat } from "./vat.js"

export type Size = "small" | "family"
export type Box = { size: Size; week: Week; extras: number[] }

const CENTS: Record<Size, number> = { small: 1200, family: 1900 }

export function boxPrice(box: Box): number {
  return withVat(box.extras.reduce((sum, extra) => sum + extra, CENTS[box.size]))
}
