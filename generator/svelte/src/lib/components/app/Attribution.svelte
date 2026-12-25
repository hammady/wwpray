<script lang="ts">
	import type { TAttribution } from '$lib/types';
	import { getAttributionLinks } from '$lib/utils';

	export let attribution: TAttribution | undefined;
	// one link per line, for narrow places such as a table cell
	export let stacked = false;

	$: links = getAttributionLinks(attribution);
</script>

{#if links.length}
	<p class="text-xs font-normal normal-case text-base-content/60" class:!my-1={stacked}>
		{#each links as { label, url }, i}
			{#if i > 0 && !stacked}{' · '}{/if}
			<a
				class:block={stacked}
				class:whitespace-nowrap={stacked}
				href={url}
				target="_blank"
				rel="noopener noreferrer"
				on:click|stopPropagation>{(stacked && i === 0 && attribution?.short_text) || label}</a
			>
		{/each}
	</p>
{/if}
