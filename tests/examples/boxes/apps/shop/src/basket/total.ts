import { boxPrice, type Box } from "@boxes/pricing"
import { withVat } from "@boxes/pricing/vat"

const TO_THE_DOOR = 250

/** All the boxes and, for fewer than two, what it costs to take them. */
export function basketTotal(boxes: Box[]): number {
  const cents = boxes.reduce((sum, box) => sum + boxPrice(box), 0)
  return boxes.length < 2 ? cents + withVat(TO_THE_DOOR) : cents
}
