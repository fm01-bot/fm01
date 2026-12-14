// The level math of shared/schemas/api/leveling.py, which the API and the bot use.

export function xpToNextLevel(level: number): number {
  const current = Math.max(level, 0);
  return 5 * current * current + 50 * current + 100;
}

export function totalXpForLevel(level: number): number {
  if (level <= 0) return 0;
  const sumSquares = ((level - 1) * level * (2 * level - 1)) / 6;
  const sum = ((level - 1) * level) / 2;
  return 5 * sumSquares + 50 * sum + 100 * level;
}

export function levelProgressFromTotalXp(totalXp: number) {
  const total = Math.max(totalXp, 0);
  let level = 0;
  while (totalXpForLevel(level + 1) <= total) level += 1;
  return { level, currentXp: total - totalXpForLevel(level), neededXp: xpToNextLevel(level), totalXp: total };
}
