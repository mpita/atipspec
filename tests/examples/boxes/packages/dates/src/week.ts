import { isHoliday } from "./holidays.js"

const DAY = 24 * 60 * 60 * 1000
const THURSDAY = 4

export type Week = { monday: Date }

export function weekOf(day: Date): Week {
  return { monday: new Date(day.getTime() - ((day.getUTCDay() + 6) % 7) * DAY) }
}

export function deliveryDay(week: Week): Date {
  let day = new Date(week.monday.getTime() + (THURSDAY - 1) * DAY)
  while (isHoliday(day)) day = new Date(day.getTime() + DAY)
  return day
}
