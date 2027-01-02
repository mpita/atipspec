export const VAT = 4

export function withVat(cents: number): number {
  return Math.round((cents * (100 + VAT)) / 100)
}
