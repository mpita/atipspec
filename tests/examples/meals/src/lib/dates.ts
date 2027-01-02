export function mondayOf(day: Date): string {
  const monday = new Date(day)
  monday.setDate(day.getDate() - ((day.getDay() + 6) % 7))
  return monday.toISOString().slice(0, 10)
}

export function dayNames(monday: string): string[] {
  return Array.from({ length: 7 }, (_, day) => {
    const date = new Date(monday)
    date.setDate(date.getDate() + day)
    return date.toLocaleDateString("en", { weekday: "long" })
  })
}
