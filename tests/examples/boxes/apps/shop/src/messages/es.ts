export default {
  thanks: (cents: number, day: Date) => `Gracias. Son ${(cents / 100).toFixed(2)} y llega el ${day.toLocaleDateString("es")}.`,
}
