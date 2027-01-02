import { Button, Card, Select } from "@mantine/core"

import {
  forget,
  load,
  save,
} from "@/lib/storage"

export function SettingsPage() {
  async function paint(theme: string | null) {
    if (!theme) return
    save("theme", theme)
    await import(`../styles/${theme}.css`)
  }

  return (
    <Card component="main">
      <Select label="Colours" data={["light", "dark"]} defaultValue={load("theme", "light")} onChange={paint} />
      <Button onClick={forget}>Forget everything</Button>
    </Card>
  )
}
