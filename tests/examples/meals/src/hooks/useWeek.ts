import { useState } from "react"

import { mondayOf } from "@/lib/dates"
import type { Week } from "@/types"

import { load, save } from "../lib/storage"

/** The dinners of this week. It starts empty each Monday. */
export function useWeek() {
  const monday = mondayOf(new Date())
  const [week, setWeek] = useState<Week>(() => {
    const kept = load<Week | null>("week", null)
    return kept?.monday === monday ? kept : { monday, dinners: Array(7).fill(null) }
  })

  function choose(day: number, recipe: string) {
    const next = { ...week, dinners: week.dinners.map((id, at) => (at === day ? recipe : id)) }
    save("week", next)
    setWeek(next)
  }

  return { week, choose }
}
