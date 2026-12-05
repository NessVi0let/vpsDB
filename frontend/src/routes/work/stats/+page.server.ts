import client, { rawClient } from '$lib/api.server';
import { m } from '$lib/paraglide/messages';
import { PathsApiWorkStatsGetParametersQueryGranularity } from '$lib/schema';
import type { FilterTagMeta } from '$lib/TagFilterInput.svelte';
import type { StatsGranularity } from '$lib/WorkStatsChart.svelte';
import type { PageServerLoad } from './$types';

const VALID_GRANULARITIES = ['yearly', 'monthly', 'year_monthly'] as const;

export const load: PageServerLoad = async ({ url, fetch }) => {
	const rawGranularity = url.searchParams.get('granularity') ?? '';
	const granularity: StatsGranularity = (VALID_GRANULARITIES as readonly string[]).includes(
		rawGranularity
	)
		? (rawGranularity as StatsGranularity)
		: 'yearly';

	const rawYear = (url.searchParams.get('year') ?? '').trim();
	const parsedYear = /^\d{4}$/.test(rawYear) ? Number(rawYear) : undefined;
	const year = granularity === 'year_monthly' ? parsedYear : undefined;

	const include_tags_raw = (url.searchParams.get('include_tags') ?? '').trim();
	const include_tags = include_tags_raw ? include_tags_raw.split(/\s+/).filter(Boolean) : [];
	const uniqueSlugs = [...new Set(include_tags)];

	const apiGranularity = Object.values(PathsApiWorkStatsGetParametersQueryGranularity).find(
		(v) => v === granularity
	);

	const [{ data: stats }, tagMetaEntries] = await Promise.all([
		client.GET('/api/work/stats', {
			fetch,
			params: {
				query: {
					granularity: apiGranularity,
					year,
					include_tags: include_tags.length ? include_tags.join(' ') : undefined
				}
			}
		}),
		Promise.all(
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
		)
	]);

	const filter_tag_meta: Record<string, FilterTagMeta> = Object.fromEntries(
		tagMetaEntries.filter((entry): entry is [string, FilterTagMeta] => entry[1] !== null)
	);

	return {
		granularity,
		include_tags,
		filter_tag_meta,
		stats,
		head: {
			title: m.work_stats_title(),
			noindex: include_tags.length > 0 || granularity !== 'yearly'
		}
	};
};
