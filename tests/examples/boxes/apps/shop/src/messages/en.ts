export default {
  thanks: (cents: number, day: Date) => `Thank you. It is ${(cents / 100).toFixed(2)} and it arrives on ${day.toDateString()}.`,
}
