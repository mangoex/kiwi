import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { tmpdir } from 'node:os';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..');
const temporaryDirectory = mkdtempSync(join(tmpdir(), 'restaurantos-history-filters-'));
try {
  execFileSync(process.execPath, [
    join(root, 'node_modules/typescript/bin/tsc'),
    '--target', 'ES2022', '--module', 'NodeNext', '--moduleResolution', 'NodeNext',
    '--outDir', temporaryDirectory, join(root, 'apps/pos-web/src/features/history/historyFilters.ts'),
  ], { cwd: root, stdio: 'pipe' });
  const filters = await import(pathToFileURL(join(temporaryDirectory, 'historyFilters.js')).href);

  // TDD-TC-508: Zona horaria local de sucursal frente a UTC en horario nocturno
  const lateNightUtc = new Date('2026-12-09T03:30:00Z');
  assert.equal(filters.localTodayIso('UTC', lateNightUtc), '2026-12-09');
  assert.equal(filters.localTodayIso('America/Mazatlan', lateNightUtc), '2026-12-08');
  assert.equal(filters.localTodayIso('America/Mexico_City', lateNightUtc), '2026-12-08');

  // El filtro Día aplica en pestaña Todos cuando hay fecha y se omite en Programados
  assert.equal(filters.shouldApplyHistoryDayFilter('all', '2026-12-08'), true);
  assert.equal(filters.shouldApplyHistoryDayFilter('all', ''), false);
  assert.equal(filters.shouldApplyHistoryDayFilter('scheduled', '2026-12-08'), false);
  assert.equal(filters.shouldApplyHistoryDayFilter('scheduled', ''), false);

  // Sincronización de zona horaria sin pisar fecha manual ni Limpiar filtros
  assert.equal(filters.resolveSyncedHistoryDay({
    currentDay: '2026-12-09',
    previousTimezone: 'UTC',
    nextTimezone: 'America/Mazatlan',
    customized: false,
    now: lateNightUtc,
  }), '2026-12-08');
  assert.equal(filters.resolveSyncedHistoryDay({
    currentDay: '',
    previousTimezone: 'UTC',
    nextTimezone: 'America/Mazatlan',
    customized: true,
    now: lateNightUtc,
  }), '');
  assert.equal(filters.resolveSyncedHistoryDay({
    currentDay: '2026-12-01',
    previousTimezone: 'America/Mazatlan',
    nextTimezone: 'America/Mexico_City',
    customized: true,
    now: lateNightUtc,
  }), '2026-12-01');

  const historySource = readFileSync(join(root, 'apps/pos-web/src/features/history/History.tsx'), 'utf8');
  assert.match(historySource, /localTodayIso\(branchTimezone\)/);
  assert.match(historySource, /shouldApplyHistoryDayFilter\(accountTab, day\)/);
  assert.match(historySource, /resolveSyncedHistoryDay\(/);
  assert.match(historySource, /localDayUtcBounds\(day, branchTimezone\)/);
  assert.match(historySource, /dayCustomizedRef\.current = true/);
  assert.doesNotMatch(historySource, /const \[day, setDay\] = useState\(''\)/);
} finally {
  assert.equal(dirname(temporaryDirectory), tmpdir());
  rmSync(temporaryDirectory, { recursive: true, force: true });
}
