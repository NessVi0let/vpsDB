import client, { rawClient } from '$lib/api.server';
import { m } from '$lib/paraglide/messages';
import {
	PathsApiWorkStatsGetParametersQueryGranularity,
	PathsApiWorkStatsTag_rankingsGetParametersQueryPeriod_mode,
	PathsApiWorkStatsTag_rankingsGetParametersQuerySort,
	WorkTagCategory,
	type components
} from '$lib/schema';
import type { FilterTagMeta } from '$lib/TagFilterInput.svelte';
import type { StatsGranularity } from '$lib/WorkStatsChart.svelte';
import type { PageServerLoad } from './$types';

export type StatsTab = 'trends' | 'rankings' | 'yearly_chart';
export type RankingPeriodMode = 'all' | 'year' | 'month';
export type RankingSort = 'count' | 'rising' | 'distinctive';

const VALID_TABS = ['trends', 'rankings', 'yearly_chart'] as const;
const VALID_GRANULARITIES = ['yearly', 'monthly', 'year_monthly'] as const;
const VALID_PERIOD_MODES = ['all', 'year', 'month'] as const;
const VALID_SORTS = ['count', 'rising', 'distinctive'] as const;
const VALID_CATEGORIES = new Set<number>(
	Object.values(WorkTagCategory).filter((v): v is number => typeof v === 'number')
);

function parseTagList(raw: string | null): string[] {
	const trimmed = (raw ?? '').trim();
	return trimmed ? trimmed.split(/\s+/).filter(Boolean) : [];
}

function parseCategory(raw: string | null): WorkTagCategory | null {
	if (!raw || !/^\d+$/.test(raw.trim())) return null;
	const n = Number(raw.trim());
	return VALID_CATEGORIES.has(n) ? (n as WorkTagCategory) : null;
}

export const load: PageServerLoad = async ({ url, fetch }) => {
	const rawTab = (url.searchParams.get('tab') ?? '').trim();
	const tab: StatsTab = (VALID_TABS as readonly string[]).includes(rawTab)
		? (rawTab as StatsTab)
		: 'trends';

	const include_tags = parseTagList(url.searchParams.get('include_tags'));
	const hide_tags = parseTagList(url.searchParams.get('hide_tags'));
	const category = parseCategory(url.searchParams.get('category'));
	const parent_tag = (url.searchParams.get('parent_tag') ?? '').trim();

	const uniqueSlugs = [...new Set([...include_tags, ...hide_tags])];
	const tagMetaPromise = Promise.all(
		uniqueSlugs.map(async (slug) => {
			const { data: tag } = await rawClient.GET('/api/tag/tag', {
				fetch,
				params: { query: { tag_slug: slug } }
			});
			return [
				slug,
				tag
					? ({
							name: tag.name,
							slug: tag.slug,
							category: tag.category,
							lang_prefs: tag.lang_prefs
						} satisfies FilterTagMeta)
					: null
			] as const;
		})
	);

	// Trends params
	const rawGranularity = url.searchParams.get('granularity') ?? '';
	const granularity: StatsGranularity = (VALID_GRANULARITIES as readonly string[]).includes(
		rawGranularity
	)
		? (rawGranularity as StatsGranularity)
		: 'yearly';
	const rawYear = (url.searchParams.get('year') ?? '').trim();
	const parsedYear = /^\d{4}$/.test(rawYear) ? Number(rawYear) : undefined;
	const rawMonth = (url.searchParams.get('month') ?? '').trim();
	const parsedMonth =
		/^\d{1,2}$/.test(rawMonth) && Number(rawMonth) >= 1 && Number(rawMonth) <= 12
			? Number(rawMonth)
			: undefined;

	// Rankings params
	const rawPeriodMode = (url.searchParams.get('period') ?? '').trim();
	const period_mode: RankingPeriodMode = (VALID_PERIOD_MODES as readonly string[]).includes(
		rawPeriodMode
	)
		? (rawPeriodMode as RankingPeriodMode)
		: 'year';
	const rawSort = (url.searchParams.get('sort') ?? '').trim();
	const sort: RankingSort = (VALID_SORTS as readonly string[]).includes(rawSort)
		? (rawSort as RankingSort)
		: 'count';
	const rawLimit = (url.searchParams.get('limit') ?? '').trim();
	const limit =
		/^\d+$/.test(rawLimit) && Number(rawLimit) >= 1 && Number(rawLimit) <= 100
			? Number(rawLimit)
			: 30;

	// Yearly chart params
	const rawTopN = (url.searchParams.get('top_n') ?? '').trim();
	const top_n =
		/^\d+$/.test(rawTopN) && Number(rawTopN) >= 1 && Number(rawTopN) <= 10 ? Number(rawTopN) : 3;

	type TabPayload = {
		stats: components['schemas']['WorkStatsResponseSchema'] | null;
		rankings: components['schemas']['TagRankingResponseSchema'] | null;
		yearly_chart: components['schemas']['YearlyTagChartResponseSchema'] | null;
	};

	const loadTabPayload = async (): Promise<TabPayload> => {
		if (tab === 'trends') {
			const apiGranularity = Object.values(PathsApiWorkStatsGetParametersQueryGranularity).find(
				(v) => v === granularity
			);
			const { data } = await client.GET('/api/work/stats', {
				fetch,
				params: {
					query: {
						granularity: apiGranularity,
						year: granularity === 'year_monthly' ? parsedYear : undefined,
						include_tags: include_tags.length ? include_tags.join(' ') : undefined
					}
				}
			});
			return { stats: data ?? null, rankings: null, yearly_chart: null };
		}
		if (tab === 'rankings') {
			const apiPeriodMode = Object.values(
				PathsApiWorkStatsTag_rankingsGetParametersQueryPeriod_mode
			).find((v) => v === period_mode);
			const apiSort = Object.values(PathsApiWorkStatsTag_rankingsGetParametersQuerySort).find(
				(v) => v === sort
			);
			const { data } = await client.GET('/api/work/stats/tag_rankings', {
				fetch,
				params: {
					query: {
						period_mode: apiPeriodMode,
						year: period_mode === 'all' ? undefined : parsedYear,
						month: period_mode === 'month' ? parsedMonth : undefined,
						category: category ?? undefined,
						parent_tag: parent_tag || undefined,
						include_tags: include_tags.length ? include_tags.join(' ') : undefined,
						hide_tags: hide_tags.length ? hide_tags.join(' ') : undefined,
						sort: apiSort,
						limit
					}
				}
			});
			return { stats: null, rankings: data ?? null, yearly_chart: null };
		}
		const { data } = await client.GET('/api/work/stats/yearly_chart', {
			fetch,
			params: {
				query: {
					category: category ?? undefined,
					parent_tag: parent_tag || undefined,
					include_tags: include_tags.length ? include_tags.join(' ') : undefined,
					hide_tags: hide_tags.length ? hide_tags.join(' ') : undefined,
					top_n
				}
			}
		});
		return { stats: null, rankings: null, yearly_chart: data ?? null };
	};

	const [tagMetaEntries, { stats, rankings, yearly_chart }] = await Promise.all([
		tagMetaPromise,
		loadTabPayload()
	]);

	const filter_tag_meta: Record<string, FilterTagMeta> = Object.fromEntries(
		tagMetaEntries.filter((entry): entry is [string, FilterTagMeta] => entry[1] !== null)
	);

	const tabTitle =
		tab === 'rankings'
			? m.work_stats_tab_rankings()
			: tab === 'yearly_chart'
				? m.work_stats_tab_yearly_chart()
				: m.work_stats_tab_trends();

	return {
		tab,
		granularity,
		period_mode,
		sort,
		limit,
		top_n,
		category,
		parent_tag,
		include_tags,
		hide_tags,
		filter_tag_meta,
		stats,
		rankings,
		yearly_chart,
		head: {
			title: m.mild_loud_shad_enchant({ type: m.work_stats_title(), name: tabTitle }),
			noindex:
				tab !== 'trends' ||
				include_tags.length > 0 ||
				hide_tags.length > 0 ||
				category !== null ||
				parent_tag !== '' ||
				granularity !== 'yearly'
		}
	};
};
