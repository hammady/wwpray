import dayjs, { Dayjs } from 'dayjs';
import relativeTime from 'dayjs/plugin/relativeTime';
import calendar from 'dayjs/plugin/calendar';
import customParseFormat from 'dayjs/plugin/customParseFormat';
import utc from 'dayjs/plugin/utc';
import { PUBLIC_FEEDBACK_EMAIL } from '$env/static/public';
import type { IMasjid, TPrayer, TAttribution, TCoordinates } from './types';
import {
	EDay,
	EGroupBy,
	EPrayer,
	FEEDBACK_EMAIL_BODY,
	FEEDBACK_EMAIL_SUBJECT,
	GROUP_BY_ROUTES,
	MINUTES_PER_HOUR,
	PRAYER_NAMES,
	SECONDS_PER_MINUTE
} from './constants';

dayjs.extend(utc);
dayjs.extend(relativeTime);
dayjs.extend(calendar);
dayjs.extend(customParseFormat);

/** Builds a mailto: link for sending feedback or requesting a new masjid be added. */
export const getFeedbackMailtoLink = () => {
	const subject = encodeURIComponent(FEEDBACK_EMAIL_SUBJECT);
	const body = encodeURIComponent(FEEDBACK_EMAIL_BODY);
	return `mailto:${PUBLIC_FEEDBACK_EMAIL}?subject=${subject}&body=${body}`;
};

/** Date helpers */
export const convertToRelativeTime = (isoDate: string) => {
	return dayjs.utc(isoDate).fromNow();
};

export const convertToCalendarTime = (dateStr?: string) => {
	if (!dateStr) return null;

	return dayjs.utc(dateStr).local().calendar(null, {
		sameDay: '[Today]',
		nextDay: '[Tomorrow]',
		nextWeek: '[Next Week]',
		lastDay: '[Yesterday]',
		lastWeek: '[Last Week]',
		sameElse: 'DD/MM/YYYY'
	});
};

export const isToday = (dateStr: string) => {
	return dayjs(dateStr).isSame(dayjs(), 'day');
};

export const isYesterday = (isoDate: string) => {
	return dayjs(isoDate).isSame(dayjs().subtract(1, 'day'), 'day');
};

export const isOlderThanAWeek = (isoDate: string) => {
	return dayjs(isoDate).isBefore(dayjs().subtract(7, 'day'), 'day');
};

export const getCurrentLocalDateTime = () => {
	return dayjs.utc().local();
};

// Set to a UTC seconds-since-midnight value to simulate a specific time of day
// Using Al Falah juma times (58500, 62700, 66600) as reference:
//   58400 → 1 min before 1st juma: all green
//   58600 → just after 1st juma: 1st red, 2nd & 3rd green
//   63000 → after 2nd juma: 1st & 2nd red, 3rd green
//   70000 → after all jumas: all red, "No upcoming Jumaa prayers" on marker
const MOCK_UTC_SECONDS: number | null = null;

export const getCurrentUTCDateSeconds = () => {
	if (MOCK_UTC_SECONDS !== null) return MOCK_UTC_SECONDS;
	const todayUTC = dayjs().utc();
	const today = todayUTC.hour(0).minute(0).second(0).millisecond(0);
	return todayUTC.diff(today, 'seconds');
};

export const getFormattedDate = (date: Dayjs) => {
	return date.format('DD MMM YYYY');
};

/** Returns a human-readable relative time for an iqama (e.g. "in 5m" or "7m ago").
 *  Uses circular modulo arithmetic so midnight wraps are handled correctly. */
export const getIqamaRelativeTime = (
	iqamaSeconds: number | null,
	_tick = 0
): { label: string; isPast: boolean } | null => {
	void _tick; // reactive dependency — pass $clock from components to trigger re-evaluation
	if (iqamaSeconds == null) return null;
	const currentTime = getCurrentUTCDateSeconds();
	const diff = ((iqamaSeconds - currentTime) % 86400 + 86400) % 86400;
	const isPast = diff > 43200;
	if (!isPast) {
		const hours = Math.floor(diff / 3600);
		const mins = Math.floor((diff % 3600) / 60);
		if (hours > 0) return { label: `in ${hours}h ${mins}m`, isPast };
		return { label: `in ${mins}m ${diff % 60}s`, isPast };
	} else {
		const secondsAgo = 86400 - diff;
		const hours = Math.floor(secondsAgo / 3600);
		const mins = Math.floor((secondsAgo % 3600) / 60);
		if (hours > 0) return { label: `${hours}h ${mins}m ago`, isPast };
		return { label: `${mins}m ${secondsAgo % 60}s ago`, isPast };
	}
};

export const getDayNameFromDate = (date: Dayjs) => {
	return date.format('dddd');
};

/** Data transformation */

const getPrayers = () => {
	const prayers: Partial<TPrayer>[] = PRAYER_NAMES.map((prayer) => ({ name: prayer }));
	const tPrayers: TPrayer[] = [];

	for (let i = 0; i < prayers.length; i++) {
		const prayer = prayers[i];
		const next = prayers[i + 1] || prayers[0];
		prayer.next = next as TPrayer;
		tPrayers.push(prayer as TPrayer);
	}

	return tPrayers;
};

export const getNextPrayerForMasjid = (masjid: {
	iqamas: Record<string, { seconds_since_midnight_utc: number | null }>;
}) => {
	const currentTime = getCurrentUTCDateSeconds();
	const prayers = getPrayers();

	const nextPrayer = prayers.find((prayer) => {
		const prayerTime = masjid.iqamas[prayer.name]?.seconds_since_midnight_utc;
		if (!prayerTime) return false;
		return prayerTime > currentTime;
	});

	if (!nextPrayer) {
		console.error('Something wrong, No next prayer found');
		return prayers[0];
	}

	return nextPrayer;
};

/** The destination of a directions link, ready to go in a URL. */
export const getDirectionsDestination = ({
	directions,
	display_name: displayName,
	address
}: {
	directions?: string;
	display_name: string;
	address: string;
}) => encodeURIComponent(directions || `${displayName}, ${address}`);

export const findMasjidWithLeastNextPrayer = (masjids: [string, IMasjid][]) => {
	const masjid = masjids[0][1];
	const nextPrayer = getNextPrayerForMasjid(masjid);

	return { masjid, nextPrayer };
};

export const getNextPrayerForMasjids = (masjids: [string, IMasjid][], now?: number) => {
	if (!masjids.length) return undefined;
	const prayers = getPrayers();
	const currentTime = typeof now === 'number' ? now : getCurrentUTCDateSeconds();

	// For each prayer, find the minimum future iqama time across all masjids
	let soonestPrayer: TPrayer | undefined = undefined;
	let soonestTime = Number.POSITIVE_INFINITY;

	for (const prayer of prayers) {
		let minTime = Number.POSITIVE_INFINITY;
		for (const [, masjid] of masjids) {
			const iqama = masjid.iqamas[prayer.name];
			if (iqama && typeof iqama.seconds_since_midnight_utc === 'number') {
				const t = iqama.seconds_since_midnight_utc;
				// Try with t as is
				if (t > currentTime && t < minTime) {
					minTime = t;
				} else if (t >= 86400) {
					// Try with t - 86400 (previous day)
					const tPrevDay = t - 86400;
					if (tPrevDay > currentTime && tPrevDay < minTime) {
						minTime = tPrevDay;
					}
				}
			}
		}
		// Only update if this prayer's soonest time is earlier than any previous
		if (minTime < soonestTime) {
			soonestTime = minTime;
			soonestPrayer = prayer;
		}
	}

	// If all prayers are in the past, return the first prayer (e.g., for after isha)
	if (!soonestPrayer) {
		soonestPrayer = prayers[0];
	}
	return soonestPrayer;
};

export const getTimeRemainingForNextPrayer = (masjids: [string, IMasjid][], now?: number) => {
	if (!masjids.length) return null;
	const currentTime = typeof now === 'number' ? now : getCurrentUTCDateSeconds();
	const nextPrayer = getNextPrayerForMasjids(masjids, currentTime);
	if (!nextPrayer) return null;

	// Find all times for that prayer
	const times: number[] = masjids
		.map(([, masjid]) => masjid.iqamas[nextPrayer.name]?.seconds_since_midnight_utc)
		.filter((t): t is number => typeof t === 'number');
	if (!times.length) return null;

	// Find the soonest future time
	const futureTimes = times.filter(t => t > currentTime);
	let soonestTime: number;
	if (futureTimes.length > 0) {
		soonestTime = Math.min(...futureTimes);
		// These futures may be in the next UTC day, try adding 86400 to current time and find again
		const newCurrentTime = currentTime + 86400;
		const newFutureTimes = times.filter(t => t > newCurrentTime);
		if (newFutureTimes.length > 0) {
			soonestTime = Math.min(...newFutureTimes);
		}
	} else {
		// All are in the past, so wrap to the earliest for the next day
		soonestTime = Math.min(...times);
	}

	let seconds = soonestTime - currentTime;
	// Wrap seconds to 0-86399 if soonestTime is in the next day or more
	if (seconds < 0 || soonestTime >= 86400) {
		seconds = ((seconds % 86400) + 86400) % 86400;
	}
	let minutes = Math.floor(seconds / SECONDS_PER_MINUTE);
	const remainingSeconds = seconds % SECONDS_PER_MINUTE;
	const hours = Math.floor(minutes / MINUTES_PER_HOUR);
	minutes = minutes % MINUTES_PER_HOUR;

	return { hours, minutes, seconds: remainingSeconds };
};

export const getSortedPrayers = (masjids: [string, IMasjid][]) => {
	if (!masjids.length) return [];

	const prayers = getPrayers();
	let nextPrayer = getNextPrayerForMasjids(masjids);
	const sortedPrayers: TPrayer[] = [];

	while (sortedPrayers.length < prayers.length) {
		if (!nextPrayer) continue;
		sortedPrayers.push(nextPrayer);
		nextPrayer = nextPrayer.next;
	}

	return sortedPrayers.map((prayer) => prayer.name);
};

export const sortMasjidsForPrayer = (masjids: [string, IMasjid][], prayerName: string) => {
	return [...masjids].sort((a, b) => {
		const aPrayer = a[1].iqamas[prayerName];
		const bPrayer = b[1].iqamas[prayerName];

		if (!aPrayer) return 1;
		if (!bPrayer) return -1;

		const aSeconds = aPrayer.seconds_since_midnight_utc ?? 0;
		const bSeconds = bPrayer.seconds_since_midnight_utc ?? 0;

		return aSeconds - bSeconds;
	});
};

export const isNextIqama = (masjids: [string, IMasjid][], masjidName: string, iqama: string) => {
	const masjid = masjids.find((m) => m[0] === masjidName)?.[1];

	if (!masjid) {
		console.error('Something wrong, masjid not found');
		return false;
	}

	return getNextPrayerForMasjid(masjid).name === iqama;
};

export const getCurrentPrayer = (masjids: [string, IMasjid][]) => {
	const sortedPrayers = getSortedPrayers(masjids);
	return sortedPrayers[sortedPrayers.length - 1];
};

export const shouldDefaultToJumas = (masjids: [string, IMasjid][]) => {
	const currentPrayer = getCurrentPrayer(masjids);

	const isFriday = dayjs().day() === EDay.Friday;
	const isZuhrNext = currentPrayer === EPrayer.Fajr;

	return isFriday && isZuhrNext;
};

export const getFilteredMasjids = (search: string, masjids: [string, IMasjid][]) =>
	// eslint-disable-next-line @typescript-eslint/no-unused-vars
	masjids.filter(([_, masjid]) => {
		const name = masjid.display_name.toLowerCase();
		const address = masjid.address.toLowerCase();
		search ??= '';
		search = search.toLowerCase();
		search = search.trim();

		return name.toLowerCase().includes(search) || address.toLowerCase().includes(search);
	});

/** Path helpers */

export const getMasjidRoute = (id: string) => {
	return `${GROUP_BY_ROUTES[EGroupBy.Masjid]}#masjid_${id}`;
};

/** Classname helpers */
export { tw } from 'tail-cn';

/** The links a data provider requires next to its times, in display order. */
export const getAttributionLinks = (attribution: TAttribution | undefined) => {
	if (!attribution) return [];
	const links = [
		{ label: attribution.text, url: attribution.url },
		{ label: 'Report an error', url: attribution.report_url }
	];
	if (attribution.claim_url) {
		links.push({ label: 'Claim this masjid', url: attribution.claim_url });
	}
	return links;
};

const EARTH_RADIUS_KM = 6371;
const toRadians = (degrees: number) => (degrees * Math.PI) / 180;

/** Straight-line (great-circle) distance in km between two coordinates, or null if unavailable. */
export const getDistanceKm = (
	from: TCoordinates | null,
	to: { latitude?: number; longitude?: number }
): number | null => {
	if (!from || typeof to.latitude !== 'number' || typeof to.longitude !== 'number') {
		return null;
	}
	const dLat = toRadians(to.latitude - from.latitude);
	const dLon = toRadians(to.longitude - from.longitude);
	const lat1 = toRadians(from.latitude);
	const lat2 = toRadians(to.latitude);

	const a =
		Math.sin(dLat / 2) * Math.sin(dLat / 2) +
		Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLon / 2) * Math.sin(dLon / 2);
	const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
	return EARTH_RADIUS_KM * c;
};

/** Formats a distance in kilometers for display (e.g. "450 m" or "2.3 km"). */
export const formatDistance = (distanceKm: number | null): string | null => {
	if (distanceKm == null) return null;
	const meters = Math.round(distanceKm * 1000);
	if (meters < 1000) {
		return `${meters} m`;
	}
	return `${distanceKm.toFixed(1)} km`;
};

/** Returns a new array of masjids sorted closest-first relative to userLocation. */
export const sortMasjidsByDistance = (
	masjids: [string, IMasjid][],
	userLocation: TCoordinates | null
) => {
	if (!userLocation) return [...masjids];
	return [...masjids].sort((a, b) => {
		const aDist = getDistanceKm(userLocation, a[1]);
		const bDist = getDistanceKm(userLocation, b[1]);

		if (aDist == null && bDist == null) return 0;
		if (aDist == null) return 1;
		if (bDist == null) return -1;

		return aDist - bDist;
	});
};
