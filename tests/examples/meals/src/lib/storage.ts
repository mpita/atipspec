/** What is kept in this browser. Nothing of it is sent anywhere. */
export function load<Value>(key: string, otherwise: Value): Value {
  const kept = localStorage.getItem(key)
  return kept ? JSON.parse(kept) : otherwise
}

export function save(key: string, value: unknown): void {
  localStorage.setItem(key, JSON.stringify(value))
}

export function forget(): void {
  localStorage.clear()
}
