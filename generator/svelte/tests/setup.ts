/** Fixtures shared by the component tests. */
import type { IMasjid } from '../src/lib/types';

export const PRAYERS = ['fajr', 'zuhr', 'asr', 'maghrib', 'isha'];

export function masjid(overrides: Partial<IMasjid> = {}): IMasjid {
	const times = ['6:00 AM', '1:00 PM', '3:00 PM', '5:00 PM', '8:00 PM'];
	const seconds = [39600, 64800, 72000, 79200, 90000];
	return {
		display_name: 'Test Masjid',
		address: '1 Main St',
		website: 'https://example.org',
		// recent, so that it is not shown as stale
		last_updated: new Date().toISOString().replace('Z', ''),
		jumas: ['First Prayer: 1:00 PM', 'Second Prayer: 2:00 PM'],
		jumas_seconds_since_midnight_utc: [64800, 68400],
		iqamas: Object.fromEntries(
			PRAYERS.map((name, i) => [name, { time: times[i], seconds_since_midnight_utc: seconds[i] }])
		),
		latitude: 43.5,
		longitude: -79.7,
		...overrides
	};
}
