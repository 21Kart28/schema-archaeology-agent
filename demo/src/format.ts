// How numbers are written. A score or share is never rounded up to perfect.

export const f1 = (value: number) => value.toFixed(2);

export function percent(share: number): string {
  if (share > 0 && share < 0.01) return "under 1%";
  if (share < 1 && share > 0.99) return "99%";
  return `${Math.round(share * 100)}%`;
}

export function dollars(usd: number): string {
  if (usd === 0) return "$0";
  return usd < 0.01 ? "under $0.01" : `$${usd.toFixed(2)}`;
}

export function seconds(value: number): string {
  if (value < 90) return `${Math.round(value)} s`;
  return `${Math.round(value / 60)} min`;
}

/** A mean over several runs keeps one decimal, a single run is a whole number. */
export const count = (value: number) => (Number.isInteger(value) ? String(value) : value.toFixed(1));

export const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
