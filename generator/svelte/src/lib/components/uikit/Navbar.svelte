<script lang="ts">
	import { browser } from '$app/environment';
	import { APP_NAME_SHORT } from '$lib/constants';
	import { filteredMasjids, masjids } from '$lib/stores/masjids';
	import { getFilteredMasjids } from '$lib/utils';
	import { onMount } from 'svelte';
	import type { FormEventHandler } from 'svelte/elements';

	// When JS is enabled, search immediately on type
	const onSearch: FormEventHandler<HTMLInputElement> = (event) => {
		const search = (event.target as HTMLInputElement).value;

		$filteredMasjids = getFilteredMasjids(search, $masjids);
	};

	$: isJSEnabled = browser;

	onMount(() => {
		isJSEnabled = true;
	});
</script>

<nav class="top-0 z-50 navbar bg-base-100 px-4 2xl:px-8 h-max sm:h-navbar shadow-md">
	<div class="flex-1">
		<a
			href="/"
			class="btn btn-ghost gap-2 flex-nowrap font-bold upper-case tracking-thin text-lg md:text-xl text-primary"
		>
			<img src="/favicon.svg" alt="" class="w-7 h-7 md:w-8 md:h-8" />
			{APP_NAME_SHORT}
		</a>
	</div>
	<div class="flex gap-4 min-w-0">
		<div class="sm:pl-6">
			{#if isJSEnabled}
				<input
					name="search"
					type="text"
					placeholder="Search for masjid"
					class="input input-bordered focus:input-primary w-32 min-[360px]:w-40 min-[390px]:w-48 sm:w-56 md:w-80 focus:border-none"
					on:input={onSearch}
				/>
			{/if}
		</div>
	</div>
</nav>
