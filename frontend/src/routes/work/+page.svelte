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

	const MIN_YEAR = 2014;
	const monthOptions = Array.from({ length: 12 }, (_, i) => i + 1);

	const pad2 = (n: number) => String(n).padStart(2, '0');
	const daysInMonth = (year: number | null, month: number) =>
		new Date(year ?? 2000, month, 0).getDate();

	const parseInitialPinpoint = (
		dateMode: 'range' | 'pinpoint',
		from: string,
		to: string,
		md: string
	): { year: string; month: string; day: string } => {
		if (md) {
			const mdMatch = /^(\d{1,2})(?:-(\d{1,2}))?$/.exec(md.trim());
			if (mdMatch) {
				return {
					year: '',
					month: String(Number(mdMatch[1])),
					day: mdMatch[2] ? String(Number(mdMatch[2])) : ''
				};
			}
		}
		if (dateMode === 'pinpoint' && from && to) {
			const fromMatch = /^(\d{4})-(\d{2})-(\d{2})$/.exec(from);
			const toMatch = /^(\d{4})-(\d{2})-(\d{2})$/.exec(to);
			if (fromMatch && toMatch && fromMatch[1] === toMatch[1]) {
				const y = Number(fromMatch[1]);
				const fm = Number(fromMatch[2]);
				const fd = Number(fromMatch[3]);
				const tm = Number(toMatch[2]);
				const td = Number(toMatch[3]);
				if (fm === 1 && fd === 1 && tm === 12 && td === 31) {
					return { year: String(y), month: '', day: '' };
				}
				if (fm === tm && fd === 1 && td === daysInMonth(y, fm)) {
					return { year: String(y), month: String(fm), day: '' };
				}
				if (fm === tm && fd === td) {
					return { year: String(y), month: String(fm), day: String(fd) };
				}
			}
		}
		return { year: '', month: '', day: '' };
	};

	let searchMode = $derived<'simple' | 'advanced'>(data.query_tags ? 'advanced' : 'simple');
	let query = $derived(data.query);
	let queryTags = $derived<string[]>(
		data.query_tags ? data.query_tags.split(' ').filter(Boolean) : []
	);
	let sort = $derived(data.sort);
	let dir = $derived(data.dir);
	let dateMode = $derived<'range' | 'pinpoint'>(data.date_mode);
	let publishedFrom = $derived(data.date_mode === 'range' ? data.published_from : '');
	let publishedTo = $derived(data.date_mode === 'range' ? data.published_to : '');
	const initialPinpoint = $derived(
		parseInitialPinpoint(data.date_mode, data.published_from, data.published_to, data.published_md)
	);
	let pinYear = $derived(initialPinpoint.year);
	let pinMonth = $derived(initialPinpoint.month);
	let pinDay = $derived(initialPinpoint.day);
	let origin = $derived(data.origin);
	let includeTags = $derived<string[]>([...data.include_tags]);
	let excludeTags = $derived<string[]>([...data.exclude_tags]);
	let tagMeta = $derived<Record<string, FilterTagMeta>>({ ...data.filter_tag_meta });

	let includeInput = $state<ReturnType<typeof TagFilterInput>>();
	let excludeInput = $state<ReturnType<typeof TagFilterInput>>();

	const currentYear = $derived(Math.max(new Date().getFullYear(), Number(pinYear) || MIN_YEAR));
	const yearOptions = $derived(
		Array.from({ length: Math.max(1, currentYear - MIN_YEAR + 1) }, (_, i) => MIN_YEAR + i)
	);

	const maxPinDays = $derived(
		pinMonth ? daysInMonth(pinYear ? Number(pinYear) : null, Number(pinMonth)) : 31
	);
	const dayOptions = $derived(Array.from({ length: maxPinDays }, (_, i) => i + 1));

	const clampPinDay = () => {
		if (!pinMonth) {
			pinDay = '';
			return;
		}
		const max = daysInMonth(pinYear ? Number(pinYear) : null, Number(pinMonth));
		if (pinDay && Number(pinDay) > max) {
			pinDay = '';
		}
	};

	const hasActiveFilters = $derived(
		Boolean(
			query.trim() ||
			queryTags.length ||
			sort !== 'submitted' ||
			dir !== 'desc' ||
			publishedFrom.trim() ||
			publishedTo.trim() ||
			data.published_md ||
			pinYear ||
			pinMonth ||
			origin ||
			includeTags.length ||
			excludeTags.length
		)
	);

	const handleClear = async (e: MouseEvent) => {
		e.preventDefault();
		includeInput?.clearPending();
		excludeInput?.clearPending();
		query = '';
		queryTags = [];
		sort = 'submitted';
		dir = 'desc';
		dateMode = 'range';
		publishedFrom = '';
		publishedTo = '';
		pinYear = '';
		pinMonth = '';
		pinDay = '';
		origin = '';
		includeTags = [];
		excludeTags = [];
		tagMeta = {};
		if (page.url.search) {
			await goto('/work');
		}
	};

	const handleSubmit = async (e: SubmitEvent) => {
		e.preventDefault();

		const entries: [string, string][] = [];
		if (query.trim()) entries.push(['query', query.trim()]);

		if (searchMode === 'simple') {
			includeInput?.commitPending();
			excludeInput?.commitPending();

			if (sort !== 'submitted' || dir !== 'desc') {
				entries.push(['sort', sort]);
				entries.push(['dir', dir]);
			}

			if (dateMode === 'range') {
				const from = publishedFrom.trim();
				const to = publishedTo.trim();
				if (from) entries.push(['published_from', from]);
				if (to) entries.push(['published_to', to]);
			} else {
				const y = pinYear ? Number(pinYear) : null;
				const mo = pinMonth ? Number(pinMonth) : null;
				const d = mo && pinDay ? Number(pinDay) : null;

				if (y !== null && mo === null) {
					entries.push(['published_from', `${y}-01-01`]);
					entries.push(['published_to', `${y}-12-31`]);
					entries.push(['date_mode', 'pinpoint']);
				} else if (y !== null && mo !== null && d === null) {
					const last = daysInMonth(y, mo);
					entries.push(['published_from', `${y}-${pad2(mo)}-01`]);
					entries.push(['published_to', `${y}-${pad2(mo)}-${pad2(last)}`]);
					entries.push(['date_mode', 'pinpoint']);
				} else if (y !== null && mo !== null && d !== null) {
					const exact = `${y}-${pad2(mo)}-${pad2(d)}`;
					entries.push(['published_from', exact]);
					entries.push(['published_to', exact]);
					entries.push(['date_mode', 'pinpoint']);
				} else if (y === null && mo !== null && d !== null) {
					entries.push(['published_md', `${pad2(mo)}-${pad2(d)}`]);
				} else if (y === null && mo !== null && d === null) {
					entries.push(['published_md', pad2(mo)]);
				}
			}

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
		<div class="mb-3 flex flex-wrap items-center gap-2">
			<span class="inline-flex">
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
		</div>

		<div class="flex flex-wrap items-center gap-1">
			<input
				type="text"
				name="query"
				class="min-w-0 flex-1 sm:flex-none"
				placeholder="{m.mean_top_antelope_love()}..."
				bind:value={query}
			/>
			<input type="submit" value={m.mean_top_antelope_love()} />
			{#if hasActiveFilters}
				<a href="/work" class="text-otodb-content-faint ml-2" onclick={handleClear}
					>{m.work_search_clear()}</a
				>
			{/if}
		</div>

		{#if searchMode === 'simple'}
			<div class="mt-2 flex flex-wrap items-end gap-4">
				<div class="flex flex-col">
					<label for="work-sort">{m.good_heavy_mayfly_spin()}</label>
					<div class="flex items-center gap-1">
						<select id="work-sort" name="sort" bind:value={sort}>
							<option value="submitted">{m.shy_quiet_anaconda_enrich()}</option>
							<option value="published">{m.work_search_sort_published()}</option>
						</select>
						<select
							id="work-sort-dir"
							name="dir"
							bind:value={dir}
							aria-label={m.good_heavy_mayfly_spin()}
						>
							<option value="desc">{m.sort_dir_desc()}</option>
							<option value="asc">{m.sort_dir_asc()}</option>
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
					<div class="flex flex-wrap items-center gap-2">
						<span>{m.work_search_published_range()}</span>
						<span class="inline-flex">
							<button
								type="button"
								class={['mode-btn', { active: dateMode === 'range' }]}
								aria-pressed={dateMode === 'range'}
								onclick={() => (dateMode = 'range')}
							>
								{m.work_search_date_mode_range()}
							</button><button
								type="button"
								class={['mode-btn', { active: dateMode === 'pinpoint' }]}
								aria-pressed={dateMode === 'pinpoint'}
								onclick={() => (dateMode = 'pinpoint')}
							>
								{m.work_search_date_mode_pinpoint()}
							</button>
						</span>
					</div>
					{#if dateMode === 'range'}
						<div class="flex flex-wrap items-center gap-1">
							<input
								id="work-published-from"
								type="date"
								min="2014-05-04"
								name="published_from"
								aria-label={m.fancy_round_quail_begin()}
								bind:value={publishedFrom}
							/>
							<span aria-hidden="true">-</span>
							<input
								id="work-published-to"
								type="date"
								min="2014-05-04"
								name="published_to"
								aria-label={m.moving_least_swift_stop()}
								bind:value={publishedTo}
							/>
						</div>
					{:else}
						<div class="flex flex-wrap items-center gap-1">
							<select
								id="work-published-year"
								aria-label={m.work_search_date_year()}
								bind:value={pinYear}
								onchange={clampPinDay}
							>
								<option value="">{m.work_search_date_unspecified()}</option>
								{#each yearOptions as y (y)}
									<option value={String(y)}>{m.work_search_year_option({ year: y })}</option>
								{/each}
							</select>
							<select
								id="work-published-month"
								aria-label={m.work_search_date_month()}
								bind:value={pinMonth}
								onchange={clampPinDay}
							>
								<option value="">{m.work_search_date_unspecified()}</option>
								{#each monthOptions as mo (mo)}
									<option value={String(mo)}>{m.work_search_month_option({ month: mo })}</option>
								{/each}
							</select>
							<select
								id="work-published-day"
								aria-label={m.work_search_date_day()}
								bind:value={pinDay}
								disabled={!pinMonth}
							>
								<option value="">{m.work_search_date_unspecified()}</option>
								{#each dayOptions as d (d)}
									<option value={String(d)}>{m.work_search_day_option({ day: d })}</option>
								{/each}
							</select>
						</div>
					{/if}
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
			<h4>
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
