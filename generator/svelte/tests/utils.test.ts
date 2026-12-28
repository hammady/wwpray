import fs from 'fs';
import path from 'path';
import { describe, it, expect } from 'vitest';
import { getNextPrayerForMasjids } from '../src/lib/utils';
import { getTimeRemainingForNextPrayer } from '../src/lib/utils';
import { getDirectionsDestination } from '../src/lib/utils';
import type { IMasjid } from '../src/lib/types';

// Helper to create a masjid with specific iqama times
function makeMasjid(iqamas: Record<string, number | null>): IMasjid {
	return {
		display_name: 'Test Masjid',
		address: '123 Test St',
		website: '',
		last_updated: '',
		jumas: [],
		jumas_seconds_since_midnight_utc: [],
		iqamas: Object.fromEntries(
			Object.entries(iqamas).map(([name, seconds]) => [name, { time: '', seconds_since_midnight_utc: seconds }])
		)
	};
}

// Helper to create masjids A, B, and C
function makeMasjidA() {
	return makeMasjid({ fajr: 25000, zuhr: 40000, asr: 60000, maghrib: 80000, isha: 90000 });
}
function makeMasjidB() {
	return makeMasjid({ fajr: 26000, zuhr: 41000, asr: 61000, maghrib: 81000, isha: 91000 });
}
function makeMasjidC() {
    // maghrib is null where time parsing was not successful
	return makeMasjid({ fajr: 27000, zuhr: 42000, asr: 62000, maghrib: null, isha: 92000 });
}
function makeMasjidPairAB(): [string, IMasjid][] {
	return [
		['A', makeMasjidA()],
		['B', makeMasjidB()],
	];
}
function makeMasjidPairAC(): [string, IMasjid][] {
    return [
        ['A', makeMasjidA()],
        ['C', makeMasjidC()],
    ];
}

// Helper to parse notified.json and return masjids as [name, IMasjid][]
function parseNotifiedMasjids(notifiedPath: string): [string, IMasjid][] {
	const notifiedRaw = fs.readFileSync(notifiedPath, 'utf-8');
	const notified = JSON.parse(notifiedRaw);
	return Object.entries(notified.masjids).map(([name, masjidRaw]) => {
		const masjid = masjidRaw as { iqamas: Record<string, { seconds_since_midnight_utc?: number | null }> };
		const iqamas: Record<string, number | null> = {};
		for (const [prayer, iqamaRaw] of Object.entries(masjid.iqamas)) {
			const iqama = iqamaRaw as { seconds_since_midnight_utc?: number | null };
			iqamas[prayer] = iqama.seconds_since_midnight_utc ?? null;
		}
		return [name, makeMasjid(iqamas)];
	});
}

describe('getNextPrayerForMasjids', () => {
	it('returns the next prayer when all prayers are in the future', () => {
		const now = 20000; // 5:33 AM
		const masjids = makeMasjidPairAB();
		const result = getNextPrayerForMasjids(masjids, now);
		expect(result?.name).toBe('fajr');
	});

	it('returns the next closest prayer by latest iqama time', () => {
		const now = 30000; // 8:00 AM
		const masjids = makeMasjidPairAB();
		const result = getNextPrayerForMasjids(masjids, now);
		expect(result?.name).toBe('zuhr');
	});

	it('returns the next prayer even if current time is after zuhr for A but before zuhr for B', () => {
		const now = 40500; // 11:21:40 AM
		const masjids = makeMasjidPairAB();
		const result = getNextPrayerForMasjids(masjids, now);
		expect(result?.name).toBe('zuhr');
	});

	it('returns the first prayer if all are in the past', () => {
		const now = 95000; // after isha
		const masjids = makeMasjidPairAB();
		const result = getNextPrayerForMasjids(masjids, now);
		expect(result?.name).toBe('fajr');
	});

	it('returns undefined if masjids is empty', () => {
		const result = getNextPrayerForMasjids([]);
		expect(result).toBeUndefined();
	});

	it('returns isha as next prayer when now is after maghrib for A but C has invalid maghrib time', () => {
		const now = 89000; // after maghrib for A (80000) where maghrib is null for C
		const masjids = makeMasjidPairAC();
		const result = getNextPrayerForMasjids(masjids, now);
		expect(result?.name).toBe('isha');
	});

	it('returns fajr as next prayer when now is after all isha for A & C', () => {
		const now = 100000; // after isha for both where maghrib is null for C
		const masjids = makeMasjidPairAC();
		const result = getNextPrayerForMasjids(masjids, now);
		expect(result?.name).toBe('fajr');
	});
});

describe('Print next prayer for each minute for notified.json masjids', () => {
	it('writes a CSV of masjid iqama times (name, fajr, zuhr, asr, maghrib, isha)', async () => {
		const notifiedPath = path.resolve(__dirname, 'notified-example.json');
		const masjids = parseNotifiedMasjids(notifiedPath);

		const prayers = ['fajr', 'zuhr', 'asr', 'maghrib', 'isha'];
		const rows = [['name', ...prayers]];
		for (const [name, masjid] of masjids) {
			const row = [name];
			for (const prayer of prayers) {
				const iqama = masjid.iqamas[prayer] as { seconds_since_midnight_utc?: number | null } | undefined;
				row.push(iqama && iqama.seconds_since_midnight_utc != null ? String(iqama.seconds_since_midnight_utc) : '');
			}
			rows.push(row);
		}
		const csv = rows.map(row => row.join(',')).join('\n');
		const outputDir = path.resolve(__dirname, 'output');
		if (!fs.existsSync(outputDir)) {
			fs.mkdirSync(outputDir);
		}
		const outPath = path.join(outputDir, 'notified_masjids_iqama_times.csv');
		fs.writeFileSync(outPath, csv, 'utf-8');
		console.log(`CSV written to ${outPath}`);
	});

	it('writes a table of now and next prayer to a CSV file and compares to reference', async () => {
		const notifiedPath = path.resolve(__dirname, 'notified-example.json');
		const masjids = parseNotifiedMasjids(notifiedPath);

		const rows = [['now_raw', 'now', 'next_prayer']];
		for (let now = 0; now < 86400; now += 60) {
			const next = getNextPrayerForMasjids(masjids, now);
			const hours = Math.floor(now / 3600).toString().padStart(2, '0');
			const minutes = Math.floor((now % 3600) / 60).toString().padStart(2, '0');
			rows.push([String(now), `${hours}:${minutes}`, next?.name ?? '']);
		}
		const csv = rows.map(row => row.join(',')).join('\n');
		const outputDir = path.resolve(__dirname, 'output');
		if (!fs.existsSync(outputDir)) {
			fs.mkdirSync(outputDir);
		}
		const outPath = path.join(outputDir, 'notified_next_prayer_table.csv');
		fs.writeFileSync(outPath, csv, 'utf-8');

		const refPath = path.resolve(__dirname, 'notified_next_prayer_table_correct.csv');
		const refCsv = fs.readFileSync(refPath, 'utf-8');
		expect(csv).toBe(refCsv);
	});
});

describe('getTimeRemainingForNextPrayer', () => {
	it('returns correct time remaining for next prayer when all prayers are in the future', () => {
		const now = 20000; // 5:33 AM
		const masjids = makeMasjidPairAB();
		const result = getTimeRemainingForNextPrayer(masjids, now);
		// Next prayer is fajr at 25000 (A), so 25000-20000 = 5000 seconds
		// 5000 seconds = 1 hour, 23 minutes, 20 seconds
		expect(result).toEqual({ hours: 1, minutes: 23, seconds: 20 });
	});

	it('returns correct time remaining for next prayer just before zuhr', () => {
		const now = 40900; // 11:21:40 AM
		const masjids = makeMasjidPairAB();
		const result = getTimeRemainingForNextPrayer(masjids, now);
		// Next prayer is zuhr at 41000 (A), so 41000-40900 = 100 seconds
		// 100 seconds = 1 minute, 40 seconds
		expect(result).toEqual({ hours: 0, minutes: 1, seconds: 40 });
	});

	it('returns correct time remaining for next prayer after zuhr', () => {
		const now = 41100; // after zuhr for both, next is asr
		const masjids = makeMasjidPairAB();
		const result = getTimeRemainingForNextPrayer(masjids, now);
		// Next prayer is asr at 60000 (A), so 60000-41100 = 18900 seconds
		// 18900 seconds = 5 hours, 15 minutes, 0 seconds
		expect(result).toEqual({ hours: 5, minutes: 15, seconds: 0 });
	});

	it('returns correct time remaining for next prayer after isha (wraps to fajr)', () => {
		const now = 95000; // after isha
		const masjids = makeMasjidPairAB();
		const result = getTimeRemainingForNextPrayer(masjids, now);
		// Next prayer is fajr at 25000 (A), so 25000-95000 = -70000 + 86400 = 16400
		// 16400 seconds = 4 hours, 33 minutes, 20 seconds
		expect(result).toEqual({ hours: 4, minutes: 33, seconds: 20 });
	});

	it('returns null if masjids is empty', () => {
		const result = getTimeRemainingForNextPrayer([], 20000);
		expect(result).toBeNull();
	});

	it('returns correct time remaining for isha when now is after maghrib for A but C has invalid maghrib time', () => {
		const now = 89000;
		const masjids = makeMasjidPairAC();
		const result = getTimeRemainingForNextPrayer(masjids, now);
		// Next isha is at 90000 (A), so 90000-89000 = 1000 seconds = 16m 40s
		expect(result).toEqual({ hours: 0, minutes: 16, seconds: 40 });
	});

	it('returns correct time remaining for fajr when now is after all isha for A & C', () => {
		const now = 100000;
		const masjids = makeMasjidPairAC();
		const result = getTimeRemainingForNextPrayer(masjids, now);
		// Next fajr is at 25000 (A), so 25000-100000 = -75000 + 86400 = 11400
		// 11400 seconds = 3 hours, 10 minutes, 0 seconds
		expect(result).toEqual({ hours: 3, minutes: 10, seconds: 0 });
	});

	it('writes a table of now, next prayer, and time remaining to a CSV file and compares with a reference CSV', async () => {
		const notifiedPath = path.resolve(__dirname, 'notified-example.json');
		const masjids = parseNotifiedMasjids(notifiedPath);

		const rows = [['now_raw', 'now', 'next_prayer', 'remaining_hours', 'remaining_minutes', 'remaining_seconds']];
		for (let now = 0; now < 86400; now += 60) {
			const next = getNextPrayerForMasjids(masjids, now);
			const remaining = getTimeRemainingForNextPrayer(masjids, now);
			const hours = Math.floor(now / 3600).toString().padStart(2, '0');
			const minutes = Math.floor((now % 3600) / 60).toString().padStart(2, '0');
			rows.push([
				String(now),
				`${hours}:${minutes}`,
				next?.name ?? '',
				remaining?.hours !== undefined ? String(remaining.hours) : '',
				remaining?.minutes !== undefined ? String(remaining.minutes) : '',
				remaining?.seconds !== undefined ? String(remaining.seconds) : ''
			]);
		}
		const csv = rows.map(row => row.join(',')).join('\n');
		const outputDir = path.resolve(__dirname, 'output');
		if (!fs.existsSync(outputDir)) {
			fs.mkdirSync(outputDir);
		}
		const outPath = path.join(outputDir, 'notified_next_prayer_time_remaining_table.csv');
		fs.writeFileSync(outPath, csv, 'utf-8');
		console.log(`CSV written to ${outPath}`);

		const refPath = path.resolve(__dirname, 'notified_next_prayer_time_remaining_table_correct.csv');
		const refCsv = fs.readFileSync(refPath, 'utf-8');
		expect(csv).toBe(refCsv);
	});
});

describe('getDirectionsDestination', () => {
	it('searches by name and address unless the masjid sets its own destination', () => {
		const masjid = { display_name: 'A Musalla', address: '1 Main St #2' };
		expect(getDirectionsDestination(masjid)).toBe('A%20Musalla%2C%201%20Main%20St%20%232');
		expect(getDirectionsDestination({ ...masjid, directions: '43.5,-79.7' })).toBe(
			'43.5%2C-79.7'
		);
	});
});
