/* The numbers that a message can change. A night without a record is null: its first value is a change too */
const NUMBERS = {
  money: (d) => d.money.month,
  sleep: (d) => d.health.sleep,
  mood: (d) => d.health.mood,
  learning: (d) => d.learning.minutes,
  workouts: (d) => d.workouts,
  tasks: (d) => d.tasks.active,
}

/* { money: 250 }: how much every number has changed between two answers of the server */
export const changes = (before, after) => Object.fromEntries(
  Object.entries(NUMBERS)
    .map(([key, value]) => [key, Math.round(((value(after) ?? 0) - (value(before) ?? 0)) * 100) / 100])
    .filter(([, change]) => change)
)
