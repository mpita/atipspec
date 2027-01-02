import { deliveryDay, weekOf, type Week } from "@boxes/dates"
import { z } from "zod"

import { basketTotal } from "./basket"

const Order = z.object({
  village: z.string(),
  door: z.string(),
  boxes: z.array(z.object({ size: z.enum(["small", "family"]), extras: z.array(z.number().int()).max(10) })).max(4),
})

const orders = new Map<string, z.infer<typeof Order>[]>()

export function takeOrder(sent: unknown): { cents: number; day: Date } {
  const order = Order.parse(sent)
  const week = weekOf(new Date())
  orders.set(key(week), [...ordersOf(week), order])
  return { cents: basketTotal(order.boxes.map((box) => ({ ...box, week }))), day: deliveryDay(week) }
}

export function ordersOf(week: Week) {
  return orders.get(key(week)) ?? []
}

function key(week: Week): string {
  return week.monday.toISOString().slice(0, 10)
}
