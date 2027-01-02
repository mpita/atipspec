import { icon } from "@boxes/map-icons"
import type { Route } from "@boxes/routes"

export function asLines(route: Route): string[] {
  return route.villages.flatMap(({ name, stops }) => [`${icon("village")} ${name}`, ...stops.map((stop) => `  ${stop.door}: ${stop.box}`)])
}
