import { KILOMETRES } from "./table.js"

export function distance(one: string, other: string): number {
  if (one === other) return 0
  return KILOMETRES[`${one} ${other}`] ?? KILOMETRES[`${other} ${one}`] ?? 50
}
