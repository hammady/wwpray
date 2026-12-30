<script lang="ts">
	import { EGroupBy, ESortBy, GROUP_BY_ROUTES } from '$lib/constants';
	import { sortBy, userLocation } from '$lib/stores/location';
	import { filteredMasjids } from '$lib/stores/masjids';
	import Divider from '../uikit/Divider.svelte';
	import Attribution from './Attribution.svelte';
	import MasjidLastUpdated from './MasjidLastUpdated.svelte';
	import SortToggle from './SortToggle.svelte';
	import SubscribeButton from './SubscribeButton.svelte';
	import {
		formatDistance,
		getDirectionsDestination,
		getDistanceKm,
		getIqamaRelativeTime,
		sortMasjidsByDistance
	} from '$lib/utils';
	import { clock } from '$lib/stores/clock';

	// Set to true to test Friday behaviour
	const isFriday = new Date().getDay() === 5;

	$: displayedMasjids =
		$sortBy === ESortBy.Distance && $userLocation
			? sortMasjidsByDistance($filteredMasjids, $userLocation)
			: $filteredMasjids;
</script>

<SortToggle defaultLabel="Default order" />

{#if $filteredMasjids}
	<div class="w-full">
		{#each displayedMasjids as [name, { display_name: displayName, jumas, jumas_seconds_since_midnight_utc: jumasSeconds, last_updated: lastUpdated, address, latitude, longitude, directions, attribution }], i (name)}
			{@const isStale = Date.now() - new Date(lastUpdated + 'Z').getTime() > 86_400_000}
			<h2>
				<a href="{GROUP_BY_ROUTES[EGroupBy.Masjid]}#masjid_{name}">
					{displayName}
				</a>
			</h2>
			<div class="not-prose mb-3">
				<SubscribeButton />
			</div>

			<MasjidLastUpdated {lastUpdated} />

			{#if latitude != null && longitude != null}
				{@const dest = getDirectionsDestination({ directions, display_name: displayName, address })}
				{@const distance = formatDistance(getDistanceKm($userLocation, { latitude, longitude }))}
				<p class="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
					{#if distance}
						<span class="text-base-content/70 font-medium tabular-nums">📍 {distance} away</span>
					{/if}
					<span class="text-base-content/50 text-xs uppercase tracking-wide">Get directions:</span>
					<a href="https://maps.apple.com/?daddr={dest}" target="_blank" rel="noopener noreferrer" class="font-semibold text-primary no-underline">🗺 Apple Maps</a>
					<a href="https://www.google.com/maps/dir/?api=1&destination={dest}" target="_blank" rel="noopener noreferrer" class="font-semibold text-primary no-underline">🗺 Google Maps</a>
				</p>
			{/if}

			<div class="px-2 md:px-4">
				<ul class:opacity-40={isStale}>
					{#each jumas as juma, j}
						{@const relTime = isFriday ? getIqamaRelativeTime(jumasSeconds?.[j] ?? null, $clock) : null}
						<li>
							<span class:line-through={relTime?.isPast} class:opacity-40={relTime?.isPast}>{juma}</span>
							{#if relTime?.label}
								<span class="inline-block min-w-[6rem] tabular-nums text-xs font-medium ml-1 {relTime.isPast ? 'text-red-500' : 'text-green-600'}">({relTime.label})</span>
							{/if}
						</li>
					{/each}
				</ul>
				<Attribution {attribution} />
				{#if i !== displayedMasjids.length - 1}
					<Divider />
				{/if}
			</div>
		{/each}
	</div>
{/if}
