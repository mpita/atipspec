import days from "./generated/holidays.json" with { type: "json" }

export function isHoliday(day: Date): boolean {
  return days.includes(day.toISOString().slice(0, 10))
}
