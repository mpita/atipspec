import { fileURLToPath } from "node:url"

import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"
import { VitePWA } from "vite-plugin-pwa"

export default defineConfig({
  plugins: [react(), VitePWA()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
})
