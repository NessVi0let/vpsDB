<script lang="ts">
	import { goto } from '$app/navigation';
	import Banner from '$lib/Banner.svelte';
	import { WorkTagCategoryMap } from '$lib/enums/workTagCategory';
	import { m } from '$lib/paraglide/messages.js';
	import { WorkTagCategory, type components } from '$lib/schema';
	import TagField from '$lib/TagField.svelte';
	import TagFilterInput, { type FilterTagMeta } from '$lib/TagFilterInput.svelte';
	import WorkTag from '$lib/WorkTag.svelte';

	type YearlyChartResponse = components['schemas']['YearlyTagChartResponseSchema'];

	interface Props {
		yearlyChart: YearlyChartResponse | null;
		topN: number;
		category: WorkTagCategory | null;
		parentTag: string;
		includeTags: string[];
		hideTags: string[];
		filterTagMeta: Record<string, FilterTagMeta>;
	}

	let {
		yearlyChart,
		topN: initTopN,
		category: initCategory,
		parentTag: initParentTag,
		includeTags: initIncludeTags,
		hideTags: initHideTags,
		filterTagMeta: initFilterTagMeta
	}: Props = $props();

	let topN = $derived<number>(initTopN);
	let category = $derived<WorkTagCategory | null>(initCategory);
	let parentTag = $derived<string>(initParentTag);
	let includeTags = $derived<string[]>([...initIncludeTags]);
	let hideTags = $derived<string[]>([...initHideTags]);
	let includeTagMeta = $derived<Record<string, FilterTagMeta>>({ ...initFilterTagMeta });
	let hideTagMeta = $derived<Record<string, FilterTagMeta>>({ ...initFilterTagMeta });
	let yearOrder = $state<'desc' | 'asc'>('desc');

	let includeInput = $state<ReturnType<typeof TagFilterInput>>();
	let hideInput = $state<ReturnType<typeof TagFilterInput>>();

	const CATEGORY_ORDER: WorkTagCategory[] = [
		WorkTagCategory.Song,
		WorkTagCategory.Source,
		WorkTagCategory.Media,
		WorkTagCategory.Creator,
		WorkTagCategory.General,
		WorkTagCategory.Meta,
		WorkTagCategory.Event
	];

	const TOP_N_OPTIONS = [3, 5];

	const rankIndices = $derived(Array.from({ length: yearlyChart?.top_n ?? topN }, (_, i) => i));
	const displayedYears = $derived.by(() => {
		const list = yearlyChart?.years ?? [];
		return yearOrder === 'desc' ? list : [...list].reverse();
	});

	const hasActiveFilters = $derived(
		Boolean(
			initTopN !== 3 ||
			initCategory !== null ||
			initParentTag !== '' ||
			initIncludeTags.length > 0 ||
			initHideTags.length > 0
		)
	);

	const buildParams = (overrides?: {
		topN?: number;
		category?: WorkTagCategory | null;
		parentTag?: string;
		includeTags?: string[];
		hideTags?: string[];
	}) => {
		const pTopN = overrides?.topN ?? topN;
		const pCat = overrides?.category !== undefined ? overrides.category : category;
		const pParent = (overrides?.parentTag !== undefined ? overrides.parentTag : parentTag).trim();
		const pInclude = overrides?.includeTags ?? includeTags;
		const pHide = overrides?.hideTags ?? hideTags;

		const entries: [string, string][] = [['tab', 'yearly_chart']];
		if (pCat !== null) entries.push(['category', String(pCat)]);
		if (pParent) entries.push(['parent_tag', pParent]);
		if (pInclude.length > 0) entries.push(['include_tags', pInclude.join(' ')]);
		if (pHide.length > 0) entries.push(['hide_tags', pHide.join(' ')]);
		if (pTopN !== 3) entries.push(['top_n', String(pTopN)]);
		return `/work/stats?${new URLSearchParams(entries).toString()}`;
	};

	const navigateWith = async (overrides?: Parameters<typeof buildParams>[0]) => {
		includeInput?.commitPending();
		hideInput?.commitPending();
		await goto(buildParams(overrides), { noScroll: true, keepFocus: true });
	};

	const handleSubmit = async (e: SubmitEvent) => {
		e.preventDefault();
		await navigateWith();
	};

	const handleClear = async (e: MouseEvent) => {
		e.preventDefault();
		includeInput?.clearPending();
		hideInput?.clearPending();
		await goto('/work/stats?tab=yearly_chart', { noScroll: true, keepFocus: true });
	};

	const buildYearRankingUrl = (year: number): string => {
		const entries: [string, string][] = [
			['tab', 'rankings'],
			['year', String(year)]
		];
		if (initCategory !== null) entries.push(['category', String(initCategory)]);
		if (initParentTag) entries.push(['parent_tag', initParentTag]);
		if (initIncludeTags.length > 0) entries.push(['include_tags', initIncludeTags.join(' ')]);
		if (initHideTags.length > 0) entries.push(['hide_tags', initHideTags.join(' ')]);
		return `/work/stats?${new URLSearchParams(entries).toString()}`;
	};

	const buildYearTagWorksUrl = (year: number, tagSlug: string): string => {
		const tags = Array.from(new Set([...initIncludeTags, tagSlug]));
		return `/work?${new URLSearchParams({
			sort: 'published',
			dir: 'desc',
			date_mode: 'pinpoint',
			published_from: `${year}-01-01`,
			published_to: `${year}-12-31`,
			include_tags: tags.join(' ')
		}).toString()}`;
	};
</script>

<p class="text-otodb-content-faint mb-4">{m.work_stats_yearly_chart_description()}</p>

<form method="get" onsubmit={handleSubmit}>
	<div class="flex flex-wrap items-end gap-4">
		<div class="flex flex-col">
			<span>{m.work_stats_top_n_label()}</span>
			<span class="mt-1 inline-flex">
				{#each TOP_N_OPTIONS as n (n)}
					<button
						type="button"
						class={['mode-btn', { active: topN === n }]}
						aria-pressed={topN === n}
						onclick={() => navigateWith({ topN: n })}
					>
						{m.work_stats_top_n_option({ n })}
					</button>
				{/each}
			</span>
		</div>

		<div class="flex flex-col">
			<span>{m.work_stats_year_order_label()}</span>
			<span class="mt-1 inline-flex">
				<button
					type="button"
					class={['mode-btn', { active: yearOrder === 'desc' }]}
					aria-pressed={yearOrder === 'desc'}
					onclick={() => (yearOrder = 'desc')}
				>
					{m.work_stats_year_order_desc()}
				</button><button
					type="button"
					class={['mode-btn', { active: yearOrder === 'asc' }]}
					aria-pressed={yearOrder === 'asc'}
					onclick={() => (yearOrder = 'asc')}
				>
					{m.work_stats_year_order_asc()}
				</button>
			</span>
		</div>
	</div>

	<div class="mt-3 flex flex-col">
		<span>{m.work_stats_category_label()}</span>
		<div class="mt-1 flex flex-wrap gap-1.5">
			<button
				type="button"
				class={['cat-btn', { active: category === null }]}
				aria-pressed={category === null}
				onclick={() => navigateWith({ category: null })}
			>
				{m.work_stats_category_all()}
			</button>
			{#each CATEGORY_ORDER as cat (cat)}
				<button
					type="button"
					class={['cat-btn', { active: category === cat }]}
					style="border-left: 4px solid {WorkTagCategoryMap[cat].color};"
					aria-pressed={category === cat}
					onclick={() => navigateWith({ category: cat })}
				>
					{WorkTagCategoryMap[cat].nameFn()}
				</button>
			{/each}
		</div>
	</div>

	<div class="mt-3 flex flex-col">
		<label for="chart-parent-tag">{m.work_stats_parent_tag_label()}</label>
		<div class="mt-1 flex flex-wrap items-center gap-2">
			<div class="relative w-full min-w-0 flex-1 sm:w-auto sm:max-w-md sm:min-w-64">
				<TagField
					bind:value={parentTag}
					type="work"
					id="chart-parent-tag"
					name="parent_tag"
					placeholder={m.work_stats_parent_tag_placeholder()}
					class="w-full px-2 py-1"
				/>
			</div>
			{#if parentTag}
				<button
					type="button"
					class="px-2 py-1"
					onclick={() => {
						parentTag = '';
						navigateWith({ parentTag: '' });
					}}
				>
					×
				</button>
			{/if}
			<input type="submit" value={m.work_stats_apply()} class="px-3 py-1" />
			{#if hasActiveFilters}
				<a
					href="/work/stats?tab=yearly_chart"
					class="text-otodb-content-faint"
					onclick={handleClear}
				>
					{m.work_stats_clear()}
				</a>
			{/if}
		</div>
		<p class="text-otodb-content-faint mt-1 text-xs">{m.work_stats_parent_tag_hint()}</p>
	</div>

	<details class="mt-3" open={initIncludeTags.length > 0 || initHideTags.length > 0}>
		<summary>{m.work_stats_advanced_filters()}</summary>
		<div class="mt-2 flex flex-col gap-3">
			<div class="flex flex-col">
				<label for="chart-include-tags">{m.work_stats_tags_label()}</label>
				<div class="mt-1">
					<TagFilterInput
						bind:this={includeInput}
						id="chart-include-tags"
						name="include_tags"
						bind:tags={includeTags}
						bind:tagMeta={includeTagMeta}
					/>
				</div>
				<p class="text-otodb-content-faint mt-1 text-xs">{m.work_stats_tags_hint()}</p>
			</div>

			<div class="flex flex-col">
				<label for="chart-hide-tags">{m.work_stats_hide_tags_label()}</label>
				<div class="mt-1">
					<TagFilterInput
						bind:this={hideInput}
						id="chart-hide-tags"
						name="hide_tags"
						bind:tags={hideTags}
						bind:tagMeta={hideTagMeta}
					/>
				</div>
				<p class="text-otodb-content-faint mt-1 text-xs">{m.work_stats_hide_tags_hint()}</p>
			</div>

			<div>
				<input type="submit" value={m.work_stats_apply()} class="px-3 py-1" />
			</div>
		</div>
	</details>
</form>

<hr class="my-5" />

{#if yearlyChart}
	{#if yearlyChart.parent_tag_not_found}
		<Banner variant="warning">
			<p>{m.work_stats_parent_tag_not_found()}</p>
		</Banner>
	{/if}

	{#if yearlyChart.parent_tag}
		<div class="mb-4 flex flex-wrap gap-4">
			<div class="border-otodb-content-faint bg-otodb-bg-primary/60 border px-3 py-2">
				<div class="text-otodb-content-faint mb-1 text-sm">
					{m.work_stats_summary_parent_scope()}
				</div>
				<div><WorkTag tag={yearlyChart.parent_tag} /></div>
			</div>
		</div>
	{/if}

	{#if displayedYears.length > 0}
		<div class="w-0 min-w-full overflow-x-auto">
			<table class="w-full border-collapse tabular-nums">
				<thead>
					<tr>
						<th class="px-3 py-1 text-left whitespace-nowrap">{m.work_stats_table_period()}</th>
						<th class="px-3 py-1 text-right whitespace-nowrap">{m.work_stats_table_count()}</th>
						{#each rankIndices as idx (idx)}
							<th class="min-w-44 px-3 py-1 text-left whitespace-nowrap">
								{m.work_stats_col_rank_nth({ n: idx + 1 })}
							</th>
						{/each}
					</tr>
				</thead>
				<tbody>
					{#each displayedYears as row (row.year)}
						<tr>
							<td class="px-3 py-2 align-top whitespace-nowrap">
								<a href={buildYearRankingUrl(row.year)} class="font-bold">
									{m.work_search_year_option({ year: row.year })}
								</a>
							</td>
							<td class="px-3 py-2 text-right align-top whitespace-nowrap">{row.work_count}</td>
							{#each rankIndices as idx (idx)}
								{@const entry = row.top_tags[idx]}
								<td class="px-3 py-2 align-top">
									{#if entry}
										<div>
											<WorkTag tag={entry.tag} />
										</div>
										<div
											class="text-otodb-content-faint mt-1 flex flex-wrap items-center gap-1.5 text-sm whitespace-nowrap"
										>
											<a href={buildYearTagWorksUrl(row.year, entry.tag.slug)}>
												{m.work_stats_count_value({ count: entry.count })}
											</a>
											<span>({entry.share.toFixed(1)}%)</span>
											{#if entry.is_new}
												<span
													class="border border-sky-600 px-1 text-xs font-bold text-sky-600"
													title={m.work_stats_badge_new_title()}
												>
													{m.work_stats_badge_new()}
												</span>
											{/if}
										</div>
									{:else}
										<span class="text-otodb-content-fainter">-</span>
									{/if}
								</td>
							{/each}
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
	{:else if !yearlyChart.parent_tag_not_found}
		<p class="text-otodb-content-faint">{m.work_stats_yearly_chart_empty()}</p>
	{/if}
{/if}

<style>
	.mode-btn {
		padding: 0.2rem 0.6rem;
		&.active {
			background-color: var(--otodb-color-content-primary);
			color: var(--otodb-color-bg-primary);
			border-color: var(--otodb-color-content-primary);
		}
	}
	.cat-btn {
		padding: 0.2rem 0.6rem;
		&.active {
			background-color: var(--otodb-color-content-primary);
			color: var(--otodb-color-bg-primary);
		}
	}
</style>
