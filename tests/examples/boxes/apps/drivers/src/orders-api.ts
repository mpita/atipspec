import type { Week } from "@boxes/dates"
import type { Stop } from "@boxes/routes"

const SHOP = process.env.SHOP ?? "http://localhost:8080"

/** What the shop answers is in apps/shop/openapi.json. */
export async function ordersOfTheShop(week: Week): Promise<Stop[]> {
  const answer = await fetch(`${SHOP}/orders?monday=${week.monday.toISOString()}`)
  const orders: { village: string; door: string; boxes: { size: string }[] }[] = await answer.json()
  return orders.flatMap(({ village, door, boxes }) => boxes.map((box) => ({ village, door, box: box.size })))
}
