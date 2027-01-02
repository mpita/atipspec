import "@mantine/core/styles.css"
import "./styles/app.css"

import { MantineProvider } from "@mantine/core"
import { createRoot } from "react-dom/client"
import { BrowserRouter } from "react-router-dom"
import { registerSW } from "virtual:pwa-register"

import { App } from "./App"

registerSW({ immediate: true })

createRoot(document.getElementById("root")!).render(
  <MantineProvider>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </MantineProvider>,
)
