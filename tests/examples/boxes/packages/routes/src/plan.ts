import { deliveryDay, type Week } from "@boxes/dates"
import groupBy from "lodash-es/groupBy.js"

import { distance } from "./distance/index.js"

export type Stop = { village: string; door: string; box: string }
export type Route = { day: Date; villages: { name: string; stops: Stop[] }[] }

/** From the farm, always to the nearest village that is left. */
export function planRoute(week: Week, stops: Stop[]): Route {
  const left = groupBy(stops, (stop) => stop.village)
  const villages: Route["villages"] = []
  let here = "farm"
  while (Object.keys(left).length) {
    here = Object.keys(left).sort((one, other) => distance(here, one) - distance(here, other))[0]
    villages.push({ name: here, stops: left[here] })
    delete left[here]
  }
  return { day: deliveryDay(week), villages }
}
