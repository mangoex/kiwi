export type HistoryAccountTab = 'all' | 'scheduled';

export function localTodayIso(timeZone: string, now: Date = new Date()): string {
  const safeZone = (timeZone || '').trim() || 'UTC';
  try {
    return new Intl.DateTimeFormat('en-CA', {
      timeZone: safeZone,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    }).format(now);
  } catch {
    return new Intl.DateTimeFormat('en-CA', {
      timeZone: 'UTC',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    }).format(now);
  }
}

export function shouldApplyHistoryDayFilter(accountTab: HistoryAccountTab, day: string): boolean {
  return accountTab !== 'scheduled' && Boolean(day.trim());
}

export function resolveSyncedHistoryDay({
  currentDay,
  previousTimezone,
  nextTimezone,
  customized,
  now = new Date(),
}: {
  currentDay: string;
  previousTimezone: string;
  nextTimezone: string;
  customized: boolean;
  now?: Date;
}): string {
  if (customized) return currentDay;
  if (!currentDay || previousTimezone !== nextTimezone) {
    return localTodayIso(nextTimezone, now);
  }
  return currentDay;
}
