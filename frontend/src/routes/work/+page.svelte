<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import Pager from '$lib/Pager.svelte';
	import { m } from '$lib/paraglide/messages.js';
	import Section from '$lib/Section.svelte';
	import TagFilterInput, { type FilterTagMeta } from '$lib/TagFilterInput.svelte';
	import TagsField from '$lib/TagsField.svelte';
	import WorkCard from '$lib/WorkCard.svelte';

	let { data } = $props();

	let searchMode = $derived<'simple' | 'advanced'>(data.query_tags ? 'advanced' : 'simple');
	let query = $derived(data.query);
	let queryTags = $derived<string[]>(
		data.query_tags ? data.query_tags.split(' ').filter(Boolean) : []
	);
	let sort = $derived(data.sort);
	let dir = $derived(data.dir);
	let publishedFrom = $derived(data.published_from);
	let publishedTo = $derived(data.published_to);
	let origin = $derived(data.origin);
	let includeTags = $derived<string[]>([...data.include_tags]);
	let excludeTags = $derived<string[]>([...data.exclude_tags]);
	let tagMeta = $derived<Record<string, FilterTagMeta>>({ ...data.filter_tag_meta });

	let includeInput = $state<ReturnType<typeof TagFilterInput>>();
	let excludeInput = $state<ReturnType<typeof TagFilterInput>>();

	const hasActiveFilters = $derived(
		Boolean(
			query.trim() ||
			queryTags.length ||
			sort ||
			publishedFrom.trim() ||
			publishedTo.trim() ||
			origin ||
			includeTags.length ||
			excludeTags.length
		)
	);

	const normalizeDateInput = (value: string) =>
		value
			.trim()
			.replace(/[０-９]/g, (c) => String.fromCharCode(c.charCodeAt(0) - 0xfee0))
			.replace(/[／/]/g, '-');

	const handleSubmit = async (e: SubmitEvent) => {
		e.preventDefault();

		const entries: [string, string][] = [];
		if (query.trim()) entries.push(['query', query.trim()]);

		if (searchMode === 'simple') {
			includeInput?.commitPending();
			excludeInput?.commitPending();

			if (sort) {
				entries.push(['sort', sort]);
				entries.push(['dir', dir]);
			}
			const normFrom = normalizeDateInput(publishedFrom);
			const normTo = normalizeDateInput(publishedTo);
			if (normFrom) entries.push(['published_from', normFrom]);
			if (normTo) entries.push(['published_to', normTo]);
			if (origin) entries.push(['origin', origin]);
			if (includeTags.length) entries.push(['include_tags', includeTags.join(' ')]);
			if (excludeTags.length) entries.push(['exclude_tags', excludeTags.join(' ')]);
		} else {
			const rawTags = queryTags.join(' ').trim();
			if (rawTags) entries.push(['tags', rawTags]);
		}

		const qs = new URLSearchParams(entries).toString();
		await goto(qs ? `/work?${qs}` : '/work');
	};
</script>

<Section
	title={m.grand_merry_fly_succeed()}
	type={m.mean_top_antelope_love()}
	menuLinks={[
		{ title: m.grand_merry_fly_succeed(), pathname: `work` },
		{ title: m.empty_legal_chicken_taste(), pathname: `tag?query=${data.query}` },
		{ title: m.grand_nice_pony_belong(), pathname: `song?query=${data.query}` },
		{
			title: m.dull_plain_angelfish_cuddle(),
			pathname: `song_attribute?query=${data.query}`
		},
		{ title: m.stale_loose_squid_cut(), pathname: `list?query=${data.query}` }
	]}
>
	<form target="_self" method="get" onsubmit={handleSubmit}>
		<div class="flex flex-wrap items-center gap-1">
			<input
				type="text"
				name="query"
				placeholder="{m.mean_top_antelope_love()}..."
				bind:value={query}
			/>
			<input type="submit" value={m.mean_top_antelope_love()} />
			<span class="ml-2 inline-flex">
				<button
					type="button"
					class={['mode-btn', { active: searchMode === 'simple' }]}
					aria-pressed={searchMode === 'simple'}
					onclick={() => (searchMode = 'simple')}
				>
					{m.work_search_mode_simple()}
				</button><button
					type="button"
					class={['mode-btn', { active: searchMode === 'advanced' }]}
					aria-pressed={searchMode === 'advanced'}
					onclick={() => (searchMode = 'advanced')}
				>
					{m.work_search_mode_advanced()}
				</button>
			</span>
			{#if hasActiveFilters}
				<a href="/work" class="text-otodb-content-faint ml-2">{m.work_search_clear()}</a>
			{/if}
		</div>

		{#if searchMode === 'simple'}
			<div class="mt-2 flex flex-wrap items-start gap-4">
				<div class="flex flex-col">
					<label for="work-sort">{m.good_heavy_mayfly_spin()}</label>
					<div class="flex items-center gap-1">
						<select id="work-sort" name="sort" bind:value={sort}>
							<option value="">{m.work_search_sort_default()}</option>
							<option value="submitted">{m.kind_vivid_niklas_savor()}</option>
							<option value="published">{m.work_search_published_range()}</option>
						</select>
						<select
							id="work-sort-dir"
							name="dir"
							bind:value={dir}
							disabled={!sort}
							aria-label={m.good_heavy_mayfly_spin()}
						>
							<option value="desc">{m.work_search_order_desc()}</option>
							<option value="asc">{m.work_search_order_asc()}</option>
						</select>
					</div>
				</div>

				<label class="flex flex-col">
					{m.work_search_origin_label()}
					<select name="origin" bind:value={origin}>
						<option value="">{m.keen_soft_crow_relish()}</option>
						<option value="author">{m.work_search_origin_author()}</option>
						<option value="reupload">{m.work_search_origin_reupload()}</option>
					</select>
				</label>

				<div class="flex flex-col">
					<span>{m.work_search_published_range()}</span>
					<div class="flex items-center gap-1">
						<input
							id="work-published-from"
							type="text"
							inputmode="numeric"
							name="published_from"
							class="w-28"
							aria-label={m.fancy_round_quail_begin()}
							pattern={'[0-9０-９]{4}(?:(?:-|/|／)[0-9０-９]{1,2}(?:(?:-|/|／)[0-9０-９]{1,2})?)?'}
							bind:value={publishedFrom}
						/>
						<span aria-hidden="true">～</span>
						<input
							id="work-published-to"
							type="text"
							inputmode="numeric"
							name="published_to"
							class="w-28"
							aria-label={m.moving_least_swift_stop()}
							pattern={'[0-9０-９]{4}(?:(?:-|/|／)[0-9０-９]{1,2}(?:(?:-|/|／)[0-9０-９]{1,2})?)?'}
							bind:value={publishedTo}
						/>
					</div>
					<span class="text-otodb-content-faint text-xs">{m.work_search_published_hint()}</span>
				</div>
			</div>

			<div class="mt-2 grid grid-cols-1 gap-x-4 gap-y-2 md:grid-cols-2">
				<div class="flex flex-col">
					<label for="work-tags-include">{m.work_search_tags_include()}</label>
					<TagFilterInput
						bind:this={includeInput}
						id="work-tags-include"
						name="include_tags"
						bind:tags={includeTags}
						bind:tagMeta
						onadd={(slug) => {
							excludeTags = excludeTags.filter((t) => t !== slug);
						}}
					/>
				</div>

				<div class="flex flex-col">
					<label for="work-tags-exclude">{m.work_search_tags_exclude()}</label>
					<TagFilterInput
						bind:this={excludeInput}
						id="work-tags-exclude"
						name="exclude_tags"
						bind:tags={excludeTags}
						bind:tagMeta
						onadd={(slug) => {
							includeTags = includeTags.filter((t) => t !== slug);
						}}
					/>
				</div>
			</div>
		{:else}
			<h4 class="mt-2">
				{m.mild_loud_shad_enchant({ type: m.empty_legal_chicken_taste(), name: '' })}
			</h4>
			<TagsField type="work" name="tags" bind:value={queryTags} class="w-full" />
			<div class="mt-1">
				<a href="/wiki/search_syntax">
					{m.swift_keen_otter_guide()}
				</a>
			</div>
		{/if}
	</form>

	<hr class="my-5" />

	<p class="text-otodb-content-faint mb-2 tabular-nums">
		{m.work_search_result_count({ count: data.results.count })}
	</p>

	<div class="grid grid-cols-[repeat(auto-fill,minmax(192px,1fr))] gap-x-4 gap-y-4">
		{#each data.results.items as work, i (i)}
			<WorkCard {work} />
		{/each}
	</div>
	<Pager n_count={data.results.count} page_size={data.batch_size} base_url={page.url.toString()} />
</Section>

<style>
	.mode-btn {
		padding: 0 0.5rem;
		&.active {
			background-color: var(--otodb-color-bg-primary);
			border-color: var(--otodb-color-content-primary);
		}
	}
</style>
