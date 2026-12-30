<script lang="ts">
	import { ESortBy } from '$lib/constants';
	import { locating, requestSortByDistance, sortBy, userLocation } from '$lib/stores/location';

	export let defaultLabel = 'Sort by time';
</script>

<div class="not-prose flex justify-end mt-3">
	{#if $sortBy === ESortBy.Distance && $userLocation}
		<button
			type="button"
			class="btn btn-sm btn-outline btn-primary"
			on:click={() => ($sortBy = ESortBy.Time)}
		>
			{defaultLabel}
		</button>
	{:else}
		<button
			type="button"
			class="btn btn-sm btn-outline btn-primary"
			disabled={$locating}
			on:click={requestSortByDistance}
		>
			{$locating ? 'Locating…' : 'Sort by distance'}
		</button>
	{/if}
</div>
