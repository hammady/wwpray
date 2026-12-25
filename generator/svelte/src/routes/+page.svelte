<script lang="ts">
	import GroupByTabs from '$lib/components/app/GroupByTabs.svelte';
	import { EGroupBy } from '$lib/constants';
	import MasjidLastUpdated from '$lib/components/app/MasjidLastUpdated.svelte';
	import { getMasjidRoute, sortMasjidsForPrayer, getSortedPrayers, getIqamaRelativeTime } from '$lib/utils';
	import { clock } from '$lib/stores/clock';
	import { goto } from '$app/navigation';
	import PrayerTimeChanged from '$lib/components/app/PrayerTimeChanged.svelte';
	import { filteredMasjids } from '$lib/stores/masjids';
	import Attribution from '$lib/components/app/Attribution.svelte';

	$: prayers = getSortedPrayers($filteredMasjids);

	const prayerEmojis: Record<string, string> = {
		fajr: '🌄',
		zuhr: '☀️',
		asr: '🌤️',
		maghrib: '🌇',
		isha: '🌙',
	};
</script>

<GroupByTabs groupBy={EGroupBy.Prayer} />

{#each prayers as prayer, i (prayer)}
	<h2 class="capitalize">
		{prayer}{prayerEmojis[prayer] ? ` ${prayerEmojis[prayer]}` : ''}

		{#if i === 0}
			(Next)
		{/if}
	</h2>
	<div class="max-w-[90vw] overflow-x-auto rounded-xl ring-1 ring-primary/30 shadow-sm">
		<table class="table table-zebra">
			<thead>
				<tr class="bg-primary text-xs uppercase tracking-wide [&>th]:!text-primary-content">
					<th>Masjid</th>
					<th>Iqama</th>
					<th>Last Updated</th>
					<th>Last Changed</th>
				</tr>
			</thead>
			<tbody>
				{#each ($clock, sortMasjidsForPrayer($filteredMasjids, prayer)) as [id, { display_name: name, iqamas, last_updated: lastUpdated, attribution }] (id)}
					{@const isStale = Date.now() - new Date(lastUpdated + 'Z').getTime() > 86_400_000}
					{@const rel = getIqamaRelativeTime(iqamas[prayer].seconds_since_midnight_utc, $clock)}
					<tr
						role="button"
						class="hover:!bg-primary/5 cursor-pointer"
						class:opacity-40={isStale}
						on:click={() => goto(getMasjidRoute(id))}
					>
						<td class="capitalize">
							<a href={getMasjidRoute(id)}>{name}</a>
							<Attribution {attribution} stacked />
						</td>
						<td>
							<span class:line-through={i === 0 && rel?.isPast}>{iqamas[prayer].time}</span>
							{#if i === 0 && rel}
								<span class="inline-block min-w-[6rem] tabular-nums text-xs font-medium ml-1 {rel.isPast ? 'text-red-500' : 'text-green-600'}">({rel.label})</span>
							{/if}
						</td>
						<td>
							<MasjidLastUpdated isShort {lastUpdated} />
						</td>
						<td>
							{#if iqamas[prayer].changed_on}
								<PrayerTimeChanged changedOn={iqamas[prayer].changed_on} />
							{/if}
						</td>
					</tr>
				{/each}
			</tbody>
		</table>
	</div>
{/each}
