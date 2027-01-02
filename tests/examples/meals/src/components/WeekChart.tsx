import { Card, Progress } from "@mantine/core"

import type { Week } from "@/types"

/** How many dinners each week had. */
export function WeekChart({ weeks }: { weeks: Week[] }) {
  return (
    <Card>
      {weeks.map((week) => (
        <Progress key={week.monday} value={(week.dinners.filter(Boolean).length / 7) * 100} />
      ))}
    </Card>
  )
}
