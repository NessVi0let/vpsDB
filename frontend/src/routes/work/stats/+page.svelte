<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { m } from '$lib/paraglide/messages.js';
	import Section from '$lib/Section.svelte';
	import TagFilterInput, { type FilterTagMeta } from '$lib/TagFilterInput.svelte';
	import WorkStatsChart, {
		type StatsGranularity,
		type WorkStatsPoint
	} from '$lib/WorkStatsChart.svelte';
	import type { StatsTab } from './+page.server';
	import TagRankingsTab from './TagRankingsTab.svelte';
	import YearlyChartTab from './YearlyChartTab.svelte';

	let { data } = $props();

	const activeTab = $derived<StatsTab>(data.tab);

	const buildTabPathname = (targetTab: StatsTab): string => {
		const entries: [string, string][] = [];
		if (targetTab !== 'trends') entries.push(['tab', targetTab]);
		if (data.include_tags.length > 0) entries.push(['include_tags', data.include_tags.join(' ')]);
		if (targetTab !== 'trends') {
			if (data.category !== null) entries.push(['category', String(data.category)]);
			if (data.parent_tag) entries.push(['parent_tag', data.parent_tag]);
			if (data.hide_tags.length > 0) entries.push(['hide_tags', data.hide_tags.join(' ')]);
		}
		const qs = new URLSearchParams(entries).toString();
		return qs ? `work/stats?${qs}` : 'work/stats';
	};

	const activeTabTitle = $derived(
		activeTab === 'rankings'
			? m.work_stats_tab_rankings()
			: activeTab === 'yearly_chart'
				? m.work_stats_tab_yearly_chart()
				: m.work_stats_tab_trends()
	);

	const tabMenuLinks = $derived([
		{
			title: m.work_stats_tab_trends(),
			pathname: buildTabPathname('trends'),
			current: activeTab === 'trends'
		},
		{
			title: m.work_stats_tab_rankings(),
			pathname: buildTabPathname('rankings'),
			current: activeTab === 'rankings'
		},
		{
			title: m.work_stats_tab_yearly_chart(),
			pathname: buildTabPathname('yearly_chart'),
			current: activeTab === 'yearly_chart'
		}
	]);

	let granularity = $derived<StatsGranularity>(data.granularity);
	let selectedYear = $derived<string>(
		data.stats?.selected_year != null ? String(data.stats.selected_year) : ''
	);
	let includeTags = $derived<string[]>([...data.include_tags]);
	let tagMeta = $derived<Record<string, FilterTagMeta>>({ ...data.filter_tag_meta });

	let tagInput = $state<ReturnType<typeof TagFilterInput>>();

	const availableYears = $derived<number[]>(data.stats?.available_years ?? []);
	const yearOptions = $derived.by(() => {
		const extra = selectedYear && /^\d{4}$/.test(selectedYear) ? [Number(selectedYear)] : [];
		return Array.from(new Set([...availableYears, ...extra])).sort((a, b) => b - a);
	});

	const points = $derived<WorkStatsPoint[]>(data.stats?.points ?? []);
	const pad2 = (n: number) => String(n).padStart(2, '0');
	const daysInMonth = (year: number, month: number) => new Date(year, month, 0).getDate();

	const formatPointPeriod = (point: WorkStatsPoint): string => {
		if (point.month == null) {
			return m.work_search_year_option({ year: point.year });
		}
		return m.work_stats_year_month_label({
			year: point.year,
			month: pad2(point.month)
		});
	};

	const buildWorkSearchUrl = (point: WorkStatsPoint): string => {
		const entries: [string, string][] = [
			['sort', 'published'],
			['dir', 'desc'],
			['date_mode', 'pinpoint']
		];
		if (point.month == null) {
			entries.push(['published_from', `${point.year}-01-01`]);
			entries.push(['published_to', `${point.year}-12-31`]);
		} else {
			const last = daysInMonth(point.year, point.month);
			entries.push(['published_from', `${point.year}-${pad2(point.month)}-01`]);
			entries.push(['published_to', `${point.year}-${pad2(point.month)}-${pad2(last)}`]);
		}
		if (data.include_tags.length > 0) {
			entries.push(['include_tags', data.include_tags.join(' ')]);
		}
		return `/work?${new URLSearchParams(entries).toString()}`;
	};

	const buildPointRankingUrl = (point: WorkStatsPoint): string => {
		const entries: [string, string][] = [['tab', 'rankings']];
		if (point.month == null) {
			entries.push(['year', String(point.year)]);
		} else {
			entries.push(['period', 'month']);
			entries.push(['year', String(point.year)]);
			entries.push(['month', String(point.month)]);
		}
		if (data.include_tags.length > 0) {
			entries.push(['include_tags', data.include_tags.join(' ')]);
		}
		return `/work/stats?${new URLSearchParams(entries).toString()}`;
	};

	const peakPoint = $derived.by(() => {
		let best: WorkStatsPoint | null = null;
		for (const p of points) {
			if (p.count > 0 && (!best || p.count > best.count)) {
				best = p;
			}
		}
		return best;
	});

	const tableRows = $derived.by(() => {
		let cumulative = 0;
		return points.map((p) => {
			cumulative += p.count;
			return { ...p, cumulative };
		});
	});

	const hasActiveFilters = $derived(
		Boolean(data.include_tags.length > 0 || data.granularity !== 'yearly' || page.url.search)
	);

	const navigateWith = async (
		nextGranularity: StatsGranularity,
		nextYear: string,
		nextTags: string[]
	) => {
		const entries: [string, string][] = [];
		if (nextGranularity !== 'yearly') {
			entries.push(['granularity', nextGranularity]);
		}
		if (nextGranularity === 'year_monthly' && nextYear) {
			entries.push(['year', nextYear]);
		}
		if (nextTags.length > 0) {
			entries.push(['include_tags', nextTags.join(' ')]);
		}
		const qs = new URLSearchParams(entries).toString();
		await goto(qs ? `/work/stats?${qs}` : '/work/stats', { noScroll: true, keepFocus: true });
	};

	const handleSubmit = async (e: SubmitEvent) => {
		e.preventDefault();
		tagInput?.commitPending();
		await navigateWith(granularity, selectedYear, includeTags);
	};

	const handleGranularityChange = async (next: StatsGranularity) => {
		tagInput?.commitPending();
		granularity = next;
		const fallbackYear =
			next === 'year_monthly'
				? selectedYear ||
					(availableYears.length ? String(availableYears[availableYears.length - 1]) : '')
				: '';
		await navigateWith(next, fallbackYear, includeTags);
	};

	const handleYearChange = async (nextYear: string) => {
		tagInput?.commitPending();
		selectedYear = nextYear;
		await navigateWith('year_monthly', nextYear, includeTags);
	};

	const shiftYear = async (delta: -1 | 1) => {
		if (!selectedYear || !/^\d{4}$/.test(selectedYear)) return;
		const nextYear = String(Number(selectedYear) + delta);
		await handleYearChange(nextYear);
	};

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

	const handleClear = async (e: MouseEvent) => {
		e.preventDefault();
		tagInput?.clearPending();
		includeTags = [];
		tagMeta = {};
		granularity = 'yearly';
		selectedYear = '';
		if (page.url.search) {
			await goto('/work/stats', { noScroll: true, keepFocus: true });
		}
	};
</script>

<Section type={m.work_stats_title()} title={activeTabTitle} menuLinks={tabMenuLinks}>
	{#if activeTab === 'trends'}
		<p class="text-otodb-content-faint mb-4">{m.work_stats_description()}</p>

		<form method="get" onsubmit={handleSubmit}>
			<div class="flex flex-wrap items-end gap-4">
				<div class="flex flex-col">
					<span>{m.work_stats_granularity()}</span>
					<span class="mt-1 inline-flex flex-wrap">
						<button
							type="button"
							class={['mode-btn', { active: granularity === 'yearly' }]}
							aria-pressed={granularity === 'yearly'}
							onclick={() => handleGranularityChange('yearly')}
						>
							{m.work_stats_granularity_yearly()}
						</button><button
							type="button"
							class={['mode-btn', { active: granularity === 'monthly' }]}
							aria-pressed={granularity === 'monthly'}
							onclick={() => handleGranularityChange('monthly')}
						>
							{m.work_stats_granularity_monthly()}
						</button><button
							type="button"
							class={['mode-btn', { active: granularity === 'year_monthly' }]}
							aria-pressed={granularity === 'year_monthly'}
							onclick={() => handleGranularityChange('year_monthly')}
						>
							{m.work_stats_granularity_year_monthly()}
						</button>
					</span>
				</div>

				{#if granularity === 'year_monthly'}
					<div class="flex flex-col">
						<label for="stats-year">{m.work_stats_target_year()}</label>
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
								id="stats-year"
								name="year"
								value={selectedYear}
								disabled={yearOptions.length === 0}
								onchange={(e) => handleYearChange(e.currentTarget.value)}
							>
								{#each yearOptions as y (y)}
									<option value={String(y)}>{m.work_search_year_option({ year: y })}</option>
								{/each}
							</select>
							<button
								type="button"
								class="px-2"
								disabled={!canGoNextYear}
								onclick={() => shiftYear(1)}
							>
								{m.work_stats_next_year()}
							</button>
						</div>
					</div>
				{/if}
			</div>

			<div class="mt-3 flex flex-col">
				<label for="stats-tags-include">{m.work_stats_tags_label()}</label>
				<div class="mt-1 flex flex-wrap items-start gap-2">
					<div class="w-full min-w-0 flex-1 sm:w-auto sm:min-w-64">
						<TagFilterInput
							bind:this={tagInput}
							id="stats-tags-include"
							name="include_tags"
							bind:tags={includeTags}
							bind:tagMeta
						/>
					</div>
					<input type="submit" value={m.work_stats_apply()} class="px-3 py-1" />
					{#if hasActiveFilters}
						<a
							href="/work/stats"
							class="text-otodb-content-faint self-center"
							onclick={handleClear}
						>
							{m.work_stats_clear()}
						</a>
					{/if}
				</div>
				<p class="text-otodb-content-faint mt-1 text-xs">{m.work_stats_tags_hint()}</p>
			</div>
		</form>

		<hr class="my-5" />

		{#if data.stats}
			<div class="mb-4 flex flex-wrap gap-4 tabular-nums">
				<div class="border-otodb-content-faint bg-otodb-bg-primary/60 border px-3 py-2">
					<div class="text-otodb-content-faint text-sm">{m.work_stats_summary_period_total()}</div>
					<div class="text-lg font-bold">
						{m.work_stats_count_value({ count: data.stats.total_count })}
					</div>
				</div>

				{#if granularity === 'year_monthly' || data.stats.undated_count > 0}
					<div class="border-otodb-content-faint bg-otodb-bg-primary/60 border px-3 py-2">
						<div class="text-otodb-content-faint text-sm">{m.work_stats_summary_all_total()}</div>
						<div class="text-lg font-bold">
							{m.work_stats_count_value({ count: data.stats.all_matching_count })}
						</div>
					</div>
				{/if}

				{#if peakPoint}
					<div class="border-otodb-content-faint bg-otodb-bg-primary/60 border px-3 py-2">
						<div class="text-otodb-content-faint text-sm">{m.work_stats_summary_peak()}</div>
						<div class="text-lg font-bold">
							{formatPointPeriod(peakPoint)} ({m.work_stats_count_value({
								count: peakPoint.count
							})})
						</div>
					</div>
				{/if}
			</div>

			{#if data.stats.undated_count > 0}
				<p class="text-otodb-content-faint mb-3 text-sm tabular-nums">
					{m.work_stats_summary_undated({ count: data.stats.undated_count })}
				</p>
			{/if}

			{#if points.length > 0}
				<WorkStatsChart {points} {granularity} includeTags={data.include_tags} />

				<details class="mt-4" open={points.length <= 24}>
					<summary class="font-bold">
						{m.work_stats_table_toggle({ count: points.length })}
					</summary>
					<div class="mt-2 w-0 min-w-full overflow-x-auto">
						<table class="w-full max-w-2xl min-w-[440px] border-collapse tabular-nums">
							<thead>
								<tr>
									<th class="px-3 py-1 text-left whitespace-nowrap"
										>{m.work_stats_table_period()}</th
									>
									<th class="px-3 py-1 text-right whitespace-nowrap"
										>{m.work_stats_table_count()}</th
									>
									<th class="px-3 py-1 text-right whitespace-nowrap"
										>{m.work_stats_table_cumulative()}</th
									>
									<th class="px-3 py-1 text-left whitespace-nowrap"
										>{m.work_stats_table_action()}</th
									>
								</tr>
							</thead>
							<tbody>
								{#each tableRows as row (row.label)}
									<tr>
										<td class="px-3 py-1 whitespace-nowrap">{formatPointPeriod(row)}</td>
										<td class="px-3 py-1 text-right whitespace-nowrap">{row.count}</td>
										<td class="px-3 py-1 text-right whitespace-nowrap">{row.cumulative}</td>
										<td class="px-3 py-1">
											{#if row.count > 0}
												<div class="flex items-center gap-3 whitespace-nowrap">
													<a href={buildWorkSearchUrl(row)}>{m.work_stats_view_works()}</a>
													<a href={buildPointRankingUrl(row)}>{m.work_stats_view_ranking()}</a>
												</div>
											{:else}
												<span class="text-otodb-content-fainter">-</span>
											{/if}
										</td>
									</tr>
								{/each}
							</tbody>
						</table>
					</div>
				</details>
			{:else}
				<p class="text-otodb-content-faint">{m.work_stats_empty()}</p>
			{/if}
		{/if}
	{:else if activeTab === 'rankings'}
		<TagRankingsTab
			rankings={data.rankings}
			periodMode={data.period_mode}
			sort={data.sort}
			limit={data.limit}
			category={data.category}
			parentTag={data.parent_tag}
			includeTags={data.include_tags}
			hideTags={data.hide_tags}
			filterTagMeta={data.filter_tag_meta}
		/>
	{:else}
		<YearlyChartTab
			yearlyChart={data.yearly_chart}
			topN={data.top_n}
			category={data.category}
			parentTag={data.parent_tag}
			includeTags={data.include_tags}
			hideTags={data.hide_tags}
			filterTagMeta={data.filter_tag_meta}
		/>
	{/if}
</Section>

<style>
	.mode-btn {
		padding: 0.2rem 0.6rem;
		&.active {
			background-color: var(--otodb-color-content-primary);
			color: var(--otodb-color-bg-primary);
			border-color: var(--otodb-color-content-primary);
		}
	}
</style>
