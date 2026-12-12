<script lang="ts">
	import { goto } from '$app/navigation';
	import Banner from '$lib/Banner.svelte';
	import { WorkTagCategoryMap } from '$lib/enums/workTagCategory';
	import { m } from '$lib/paraglide/messages.js';
	import { WorkTagCategory, type components } from '$lib/schema';
	import TagField from '$lib/TagField.svelte';
	import TagFilterInput, { type FilterTagMeta } from '$lib/TagFilterInput.svelte';
	import WorkTag from '$lib/WorkTag.svelte';
	import type { RankingPeriodMode, RankingSort } from './+page.server';

	type TagRankingResponse = components['schemas']['TagRankingResponseSchema'];

	interface Props {
		rankings: TagRankingResponse | null;
		periodMode: RankingPeriodMode;
		sort: RankingSort;
		limit: number;
		category: WorkTagCategory | null;
		parentTag: string;
		includeTags: string[];
		hideTags: string[];
		filterTagMeta: Record<string, FilterTagMeta>;
	}

	let {
		rankings,
		periodMode: initPeriodMode,
		sort: initSort,
		limit: initLimit,
		category: initCategory,
		parentTag: initParentTag,
		includeTags: initIncludeTags,
		hideTags: initHideTags,
		filterTagMeta: initFilterTagMeta
	}: Props = $props();

	let periodMode = $derived<RankingPeriodMode>(initPeriodMode);
	let sort = $derived<RankingSort>(initSort);
	let limit = $derived<number>(initLimit);
	let category = $derived<WorkTagCategory | null>(initCategory);
	let parentTag = $derived<string>(initParentTag);
	let includeTags = $derived<string[]>([...initIncludeTags]);
	let hideTags = $derived<string[]>([...initHideTags]);
	let includeTagMeta = $derived<Record<string, FilterTagMeta>>({ ...initFilterTagMeta });
	let hideTagMeta = $derived<Record<string, FilterTagMeta>>({ ...initFilterTagMeta });
	let selectedYear = $derived<string>(
		rankings?.selected_year != null ? String(rankings.selected_year) : ''
	);
	let selectedMonth = $derived<number>(rankings?.selected_month ?? 1);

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

	const LIMIT_OPTIONS = [20, 30, 50, 100];
	const MONTHS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12];

	const availableYears = $derived<number[]>(rankings?.available_years ?? []);
	const yearOptions = $derived.by(() => {
		const extra = selectedYear && /^\d{4}$/.test(selectedYear) ? [Number(selectedYear)] : [];
		return Array.from(new Set([...availableYears, ...extra])).sort((a, b) => b - a);
	});
	const minAvailableYear = $derived(availableYears.length ? availableYears[0] : null);
	const maxAvailableYear = $derived(
		availableYears.length ? availableYears[availableYears.length - 1] : null
	);
	const currentYearNum = $derived(
		selectedYear && /^\d{4}$/.test(selectedYear) ? Number(selectedYear) : null
	);
	const canGoPrevYear = $derived(
		currentYearNum !== null && minAvailableYear !== null && currentYearNum > minAvailableYear
	);
	const canGoNextYear = $derived(
		currentYearNum !== null && maxAvailableYear !== null && currentYearNum < maxAvailableYear
	);

	const pad2 = (n: number) => String(n).padStart(2, '0');
	const daysInMonth = (y: number, mo: number) => new Date(y, mo, 0).getDate();

	const items = $derived(rankings?.items ?? []);
	const maxCount = $derived(items.reduce((acc, item) => Math.max(acc, item.count), 0));

	const hasActiveFilters = $derived(
		Boolean(
			initPeriodMode !== 'year' ||
			initSort !== 'count' ||
			initLimit !== 30 ||
			initCategory !== null ||
			initParentTag !== '' ||
			initIncludeTags.length > 0 ||
			initHideTags.length > 0
		)
	);

	const buildParams = (overrides?: {
		periodMode?: RankingPeriodMode;
		year?: string;
		month?: number;
		category?: WorkTagCategory | null;
		parentTag?: string;
		includeTags?: string[];
		hideTags?: string[];
		sort?: RankingSort;
		limit?: number;
	}) => {
		const pMode = overrides?.periodMode ?? periodMode;
		const pYear = overrides?.year !== undefined ? overrides.year : selectedYear;
		const pMonth = overrides?.month !== undefined ? overrides.month : selectedMonth;
		const pCat = overrides?.category !== undefined ? overrides.category : category;
		const pParent = (overrides?.parentTag !== undefined ? overrides.parentTag : parentTag).trim();
		const pInclude = overrides?.includeTags ?? includeTags;
		const pHide = overrides?.hideTags ?? hideTags;
		const pSort = pMode === 'all' ? 'count' : (overrides?.sort ?? sort);
		const pLimit = overrides?.limit ?? limit;

		const entries: [string, string][] = [['tab', 'rankings']];
		if (pMode !== 'year') entries.push(['period', pMode]);
		if (pMode !== 'all' && pYear) entries.push(['year', pYear]);
		if (pMode === 'month' && pMonth) entries.push(['month', String(pMonth)]);
		if (pCat !== null) entries.push(['category', String(pCat)]);
		if (pParent) entries.push(['parent_tag', pParent]);
		if (pInclude.length > 0) entries.push(['include_tags', pInclude.join(' ')]);
		if (pHide.length > 0) entries.push(['hide_tags', pHide.join(' ')]);
		if (pSort !== 'count') entries.push(['sort', pSort]);
		if (pLimit !== 30) entries.push(['limit', String(pLimit)]);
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

	const shiftYear = async (delta: -1 | 1) => {
		if (currentYearNum === null) return;
		await navigateWith({ year: String(currentYearNum + delta) });
	};

	const shiftMonth = async (delta: -1 | 1) => {
		if (currentYearNum === null) return;
		let nextYear = currentYearNum;
		let nextMonth = selectedMonth + delta;
		if (nextMonth < 1) {
			nextYear -= 1;
			nextMonth = 12;
		} else if (nextMonth > 12) {
			nextYear += 1;
			nextMonth = 1;
		}
		await navigateWith({ periodMode: 'month', year: String(nextYear), month: nextMonth });
	};

	const handleClear = async (e: MouseEvent) => {
		e.preventDefault();
		includeInput?.clearPending();
		hideInput?.clearPending();
		await goto('/work/stats?tab=rankings', { noScroll: true, keepFocus: true });
	};

	const formatSelectedPeriodLabel = (): string => {
		if (!rankings) return '';
		if (rankings.period_mode === 'all') return m.work_stats_period_all();
		if (rankings.period_mode === 'year' && rankings.selected_year != null) {
			return m.work_search_year_option({ year: rankings.selected_year });
		}
		if (
			rankings.period_mode === 'month' &&
			rankings.selected_year != null &&
			rankings.selected_month != null
		) {
			return m.work_stats_year_month_label({
				year: rankings.selected_year,
				month: pad2(rankings.selected_month)
			});
		}
		return '-';
	};

	const formatDelta = (delta: number): string => {
		if (delta > 0) return `+${delta}`;
		if (delta < 0) return String(delta);
		return '±0';
	};

	const buildWorkSearchUrl = (tagSlug: string): string => {
		const tags = Array.from(new Set([...initIncludeTags, tagSlug]));
		const entries: [string, string][] = [
			['sort', 'published'],
			['dir', 'desc'],
			['include_tags', tags.join(' ')]
		];
		if (rankings?.period_mode === 'year' && rankings.selected_year != null) {
			entries.push(['date_mode', 'pinpoint']);
			entries.push(['published_from', `${rankings.selected_year}-01-01`]);
			entries.push(['published_to', `${rankings.selected_year}-12-31`]);
		} else if (
			rankings?.period_mode === 'month' &&
			rankings.selected_year != null &&
			rankings.selected_month != null
		) {
			const last = daysInMonth(rankings.selected_year, rankings.selected_month);
			entries.push(['date_mode', 'pinpoint']);
			entries.push([
				'published_from',
				`${rankings.selected_year}-${pad2(rankings.selected_month)}-01`
			]);
			entries.push([
				'published_to',
				`${rankings.selected_year}-${pad2(rankings.selected_month)}-${pad2(last)}`
			]);
		}
		return `/work?${new URLSearchParams(entries).toString()}`;
	};

	const buildTrendUrl = (tagSlug: string): string => {
		const tags = Array.from(new Set([...initIncludeTags, tagSlug]));
		return `/work/stats?${new URLSearchParams({ include_tags: tags.join(' ') }).toString()}`;
	};
</script>

<p class="text-otodb-content-faint mb-4">{m.work_stats_rankings_description()}</p>

<form method="get" onsubmit={handleSubmit}>
	<div class="flex flex-wrap items-end gap-4">
		<div class="flex flex-col">
			<span>{m.work_stats_period_mode()}</span>
			<span class="mt-1 inline-flex flex-wrap">
				<button
					type="button"
					class={['mode-btn', { active: periodMode === 'year' }]}
					aria-pressed={periodMode === 'year'}
					onclick={() =>
						navigateWith({
							periodMode: 'year',
							year:
								selectedYear ||
								(availableYears.length ? String(availableYears[availableYears.length - 1]) : '')
						})}
				>
					{m.work_stats_period_year()}
				</button><button
					type="button"
					class={['mode-btn', { active: periodMode === 'month' }]}
					aria-pressed={periodMode === 'month'}
					onclick={() =>
						navigateWith({
							periodMode: 'month',
							year:
								selectedYear ||
								(availableYears.length ? String(availableYears[availableYears.length - 1]) : '')
						})}
				>
					{m.work_stats_period_month()}
				</button><button
					type="button"
					class={['mode-btn', { active: periodMode === 'all' }]}
					aria-pressed={periodMode === 'all'}
					onclick={() => navigateWith({ periodMode: 'all', sort: 'count' })}
				>
					{m.work_stats_period_all()}
				</button>
			</span>
		</div>

		{#if periodMode !== 'all'}
			<div class="flex flex-col">
				<label for="ranking-year">{m.work_stats_target_year()}</label>
				<div class="mt-1 flex items-center gap-1">
					<button
						type="button"
						class="px-2"
						disabled={!canGoPrevYear}
						onclick={() => shiftYear(-1)}
					>
						{m.work_stats_prev_year()}
					</button>
					<select
						id="ranking-year"
						name="year"
						value={selectedYear}
						disabled={yearOptions.length === 0}
						onchange={(e) => navigateWith({ year: e.currentTarget.value })}
					>
						{#each yearOptions as y (y)}
							<option value={String(y)}>{m.work_search_year_option({ year: y })}</option>
						{/each}
					</select>
					<button type="button" class="px-2" disabled={!canGoNextYear} onclick={() => shiftYear(1)}>
						{m.work_stats_next_year()}
					</button>
				</div>
			</div>
		{/if}

		{#if periodMode === 'month'}
			<div class="flex flex-col">
				<label for="ranking-month">{m.work_stats_target_month()}</label>
				<div class="mt-1 flex items-center gap-1">
					<button
						type="button"
						class="px-2"
						disabled={currentYearNum === null ||
							(minAvailableYear !== null &&
								currentYearNum <= minAvailableYear &&
								selectedMonth <= 1)}
						onclick={() => shiftMonth(-1)}
					>
						{m.work_stats_prev_month()}
					</button>
					<select
						id="ranking-month"
						name="month"
						value={String(selectedMonth)}
						onchange={(e) => navigateWith({ month: Number(e.currentTarget.value) })}
					>
						{#each MONTHS as mo (mo)}
							<option value={String(mo)}>{m.work_stats_month_short({ month: mo })}</option>
						{/each}
					</select>
					<button
						type="button"
						class="px-2"
						disabled={currentYearNum === null ||
							(maxAvailableYear !== null &&
								currentYearNum >= maxAvailableYear &&
								selectedMonth >= 12)}
						onclick={() => shiftMonth(1)}
					>
						{m.work_stats_next_month()}
					</button>
				</div>
			</div>
		{/if}

		<div class="flex flex-col">
			<span>{m.work_stats_sort_label()}</span>
			<span class="mt-1 inline-flex flex-wrap">
				<button
					type="button"
					class={['mode-btn', { active: sort === 'count' || periodMode === 'all' }]}
					aria-pressed={sort === 'count' || periodMode === 'all'}
					onclick={() => navigateWith({ sort: 'count' })}
				>
					{m.work_stats_sort_count()}
				</button><button
					type="button"
					class={['mode-btn', { active: periodMode !== 'all' && sort === 'rising' }]}
					aria-pressed={periodMode !== 'all' && sort === 'rising'}
					disabled={periodMode === 'all'}
					onclick={() => navigateWith({ sort: 'rising' })}
				>
					{m.work_stats_sort_rising()}
				</button><button
					type="button"
					class={['mode-btn', { active: periodMode !== 'all' && sort === 'distinctive' }]}
					aria-pressed={periodMode !== 'all' && sort === 'distinctive'}
					disabled={periodMode === 'all'}
					onclick={() => navigateWith({ sort: 'distinctive' })}
				>
					{m.work_stats_sort_distinctive()}
				</button>
			</span>
		</div>

		<div class="flex flex-col">
			<label for="ranking-limit">{m.work_stats_limit_label()}</label>
			<select
				id="ranking-limit"
				class="mt-1"
				value={String(limit)}
				onchange={(e) => navigateWith({ limit: Number(e.currentTarget.value) })}
			>
				{#each LIMIT_OPTIONS as n (n)}
					<option value={String(n)}>{m.work_stats_limit_option({ n })}</option>
				{/each}
			</select>
		</div>
	</div>

	{#if periodMode === 'all'}
		<p class="text-otodb-content-faint mt-1 text-xs">{m.work_stats_sort_period_required_hint()}</p>
	{/if}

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
		<label for="ranking-parent-tag">{m.work_stats_parent_tag_label()}</label>
		<div class="mt-1 flex flex-wrap items-center gap-2">
			<div class="relative w-full min-w-0 flex-1 sm:w-auto sm:max-w-md sm:min-w-64">
				<TagField
					bind:value={parentTag}
					type="work"
					id="ranking-parent-tag"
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
				<a href="/work/stats?tab=rankings" class="text-otodb-content-faint" onclick={handleClear}>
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
				<label for="ranking-include-tags">{m.work_stats_tags_label()}</label>
				<div class="mt-1">
					<TagFilterInput
						bind:this={includeInput}
						id="ranking-include-tags"
						name="include_tags"
						bind:tags={includeTags}
						bind:tagMeta={includeTagMeta}
					/>
				</div>
				<p class="text-otodb-content-faint mt-1 text-xs">{m.work_stats_tags_hint()}</p>
			</div>

			<div class="flex flex-col">
				<label for="ranking-hide-tags">{m.work_stats_hide_tags_label()}</label>
				<div class="mt-1">
					<TagFilterInput
						bind:this={hideInput}
						id="ranking-hide-tags"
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

{#if rankings}
	{#if rankings.parent_tag_not_found}
		<Banner variant="warning">
			<p>{m.work_stats_parent_tag_not_found()}</p>
		</Banner>
	{/if}

	<div class="mb-4 flex flex-wrap gap-4 tabular-nums">
		<div class="border-otodb-content-faint bg-otodb-bg-primary/60 border px-3 py-2">
			<div class="text-otodb-content-faint text-sm">{m.work_stats_summary_selected_period()}</div>
			<div class="text-lg font-bold">{formatSelectedPeriodLabel()}</div>
		</div>

		<div class="border-otodb-content-faint bg-otodb-bg-primary/60 border px-3 py-2">
			<div class="text-otodb-content-faint text-sm">{m.work_stats_summary_work_count()}</div>
			<div class="flex items-baseline gap-2">
				<span class="text-lg font-bold">
					{m.work_stats_count_value({ count: rankings.period_work_count })}
				</span>
				{#if rankings.prev_work_count != null}
					{@const wDiff = rankings.period_work_count - rankings.prev_work_count}
					<span
						class={[
							'text-sm',
							wDiff > 0
								? 'text-green-600'
								: wDiff < 0
									? 'text-red-600'
									: 'text-otodb-content-fainter'
						]}
					>
						({m.work_stats_prev_period_diff({ diff: formatDelta(wDiff) })})
					</span>
				{/if}
			</div>
		</div>

		{#if rankings.parent_tag}
			<div class="border-otodb-content-faint bg-otodb-bg-primary/60 border px-3 py-2">
				<div class="text-otodb-content-faint mb-1 text-sm">
					{m.work_stats_summary_parent_scope()}
				</div>
				<div><WorkTag tag={rankings.parent_tag} /></div>
			</div>
		{/if}
	</div>

	{#if items.length > 0}
		<div class="w-0 min-w-full overflow-x-auto">
			<table class="w-full border-collapse tabular-nums">
				<thead>
					<tr>
						<th class="w-12 px-2 py-1 text-right">{m.work_stats_col_rank()}</th>
						<th class="px-3 py-1 text-left">{m.work_stats_col_tag()}</th>
						<th class="min-w-52 px-3 py-1 text-left">{m.work_stats_col_count_share()}</th>
						{#if rankings.period_mode !== 'all'}
							<th class="px-3 py-1 text-right whitespace-nowrap">{m.work_stats_col_vs_prev()}</th>
							<th
								class="px-3 py-1 text-right whitespace-nowrap"
								title={m.work_stats_distinctiveness_title()}
							>
								{m.work_stats_col_distinctiveness()}
							</th>
						{/if}
						<th class="px-3 py-1 text-left whitespace-nowrap">{m.work_stats_col_actions()}</th>
					</tr>
				</thead>
				<tbody>
					{#each items as item (item.tag.id)}
						{@const barPct =
							maxCount > 0 ? Math.max(2, Math.round((item.count / maxCount) * 100)) : 0}
						{@const catColor = WorkTagCategoryMap[item.tag.category].color}
						<tr>
							<td class="px-2 py-1.5 text-right font-bold">{item.rank}</td>
							<td class="px-3 py-1.5">
								<div class="flex flex-wrap items-center gap-1.5">
									<WorkTag tag={item.tag} />
									{#if item.is_new}
										<span
											class="border border-sky-600 px-1 text-xs font-bold text-sky-600"
											title={m.work_stats_badge_new_title()}
										>
											{m.work_stats_badge_new()}
										</span>
									{/if}
								</div>
							</td>
							<td class="px-3 py-1.5">
								<div class="flex items-center gap-2">
									<div
										class="border-otodb-content-faint/40 bg-otodb-bg-primary/80 h-2.5 w-28 shrink-0 border"
									>
										<div
											class="h-full"
											style="width: {barPct}%; background-color: {catColor};"
										></div>
									</div>
									<span class="whitespace-nowrap">
										<strong>{item.count}</strong>
										<span class="text-otodb-content-faint text-sm">
											({item.share.toFixed(1)}%)
										</span>
									</span>
								</div>
							</td>
							{#if rankings.period_mode !== 'all'}
								<td class="px-3 py-1.5 text-right whitespace-nowrap">
									{#if item.delta != null}
										<span
											class={[
												'font-bold',
												item.delta > 0
													? 'text-green-600'
													: item.delta < 0
														? 'text-red-600'
														: 'text-otodb-content-fainter'
											]}
										>
											{formatDelta(item.delta)}
										</span>
										<span class="text-otodb-content-fainter ml-1 text-xs">
											{#if item.prev_rank != null}
												({m.work_stats_prev_rank_label({ rank: item.prev_rank })})
											{:else}
												({m.work_stats_prev_rank_none()})
											{/if}
										</span>
									{:else}
										<span class="text-otodb-content-fainter">-</span>
									{/if}
								</td>
								<td
									class="px-3 py-1.5 text-right whitespace-nowrap"
									title={m.work_stats_distinctiveness_title()}
								>
									{#if item.distinctiveness != null}
										<span class={{ 'font-bold text-amber-600': item.distinctiveness >= 2.0 }}>
											{m.work_stats_distinctiveness_value({
												value: item.distinctiveness.toFixed(2)
											})}
										</span>
									{:else}
										<span class="text-otodb-content-fainter">-</span>
									{/if}
								</td>
							{/if}
							<td class="px-3 py-1.5 whitespace-nowrap">
								<div class="flex items-center gap-3">
									<a href={buildWorkSearchUrl(item.tag.slug)}>{m.work_stats_view_works()}</a>
									<a href={buildTrendUrl(item.tag.slug)}>{m.work_stats_view_trend()}</a>
								</div>
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
	{:else if !rankings.parent_tag_not_found}
		<p class="text-otodb-content-faint">{m.work_stats_rankings_empty()}</p>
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
