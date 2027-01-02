import { lazy, Suspense } from "react"
import { Route, Routes } from "react-router-dom"

import { Header } from "@/components/Header"

const WeekPage = lazy(() => import("@/pages/WeekPage"))
const RecipePage = lazy(() => import("./pages/RecipePage"))
const ShoppingPage = lazy(() => import("@/pages/ShoppingPage"))
const SettingsPage = lazy(() =>
  import("@/pages/SettingsPage").then((page) => ({ default: page.SettingsPage })),
)

/** What the header links to. */
export const LINKS = { "/": "Week", "/shopping": "Shopping", "/settings": "Settings" }

export function App() {
  return (
    <>
      <Header />
      <Suspense fallback={null}>
        <Routes>
          <Route path="/" element={<WeekPage />} />
          <Route path="/recipes/:id" element={<RecipePage />} />
          <Route path="/shopping" element={<ShoppingPage />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Routes>
      </Suspense>
    </>
  )
}
