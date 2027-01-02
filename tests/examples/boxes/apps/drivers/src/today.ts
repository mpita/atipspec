import { weekOf } from "@boxes/dates"
import { planRoute } from "@boxes/routes"

import { ordersOfTheShop } from "~/orders-api.js"

import { asLines } from "./plan.js"

export async function today(now: Date): Promise<{ day: Date; lines: string[] }> {
  const week = weekOf(now)
  const route = planRoute(week, await ordersOfTheShop(week))
  return { day: route.day, lines: asLines(route) }
}
