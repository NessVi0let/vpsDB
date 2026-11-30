import client, { rawClient } from '$lib/api.server';
import { m } from '$lib/paraglide/messages';
import {
	PathsApiWorkSearchGetParametersQueryOrderAnyOf0,
	PathsApiWorkSearchGetParametersQueryOriginAnyOf0
} from '$lib/schema';
import type { FilterTagMeta } from '$lib/TagFilterInput.svelte';
import type { PageServerLoad } from './$types';

const VALID_SORTS = ['submitted', 'published'] as const;
const VALID_DIRS = ['desc', 'asc'] as const;
const VALID_ORIGINS = ['author', 'reupload'] as const;

type SortField = (typeof VALID_SORTS)[number];
type SortDir = (typeof VALID_DIRS)[number];
type OriginFilter = (typeof VALID_ORIGINS)[number] | '';
type DateMode = 'range' | 'pinpoint';
type ApiOrder = PathsApiWorkSearchGetParametersQueryOrderAnyOf0;
type ApiOrigin = PathsApiWorkSearchGetParametersQueryOriginAnyOf0;

export const load: PageServerLoad = async ({ url, fetch }) => {
	const batch_size = 20;
	const query = url.searchParams.get('query') ?? '';
	const tags = url.searchParams.get('tags') ?? '';

	const rawSort = url.searchParams.get('sort') ?? '';
	const sort: SortField = (VALID_SORTS as readonly string[]).includes(rawSort)
		? (rawSort as SortField)
		: 'submitted';
	const rawDir = url.searchParams.get('dir') ?? '';
	const dir: SortDir = (VALID_DIRS as readonly string[]).includes(rawDir)
		? (rawDir as SortDir)
		: 'desc';

	// Preserve `order:` metatags in advanced `tags` queries unless `sort` is explicitly given.
	const candidateOrder = tags && !rawSort ? '' : `${sort}_${dir}`;
	const order: ApiOrder | undefined =
		candidateOrder &&
		Object.values(PathsApiWorkSearchGetParametersQueryOrderAnyOf0).includes(
			candidateOrder as ApiOrder
		)
			? (candidateOrder as ApiOrder)
			: undefined;

	const published_from = (url.searchParams.get('published_from') ?? '').trim();
	const published_to = (url.searchParams.get('published_to') ?? '').trim();
	const published_md = (url.searchParams.get('published_md') ?? '').trim();
	const rawDateMode = url.searchParams.get('date_mode');
	const date_mode: DateMode = published_md || rawDateMode === 'pinpoint' ? 'pinpoint' : 'range';

	const rawOrigin = url.searchParams.get('origin') ?? '';
	const origin: OriginFilter = (VALID_ORIGINS as readonly string[]).includes(rawOrigin)
		? (rawOrigin as OriginFilter)
		: '';
	const apiOrigin: ApiOrigin | undefined =
		origin &&
		Object.values(PathsApiWorkSearchGetParametersQueryOriginAnyOf0).includes(origin as ApiOrigin)
			? (origin as ApiOrigin)
			: undefined;

	const include_tags_raw = (url.searchParams.get('include_tags') ?? '').trim();
	const exclude_tags_raw = (url.searchParams.get('exclude_tags') ?? '').trim();
	const include_tags = include_tags_raw ? include_tags_raw.split(/\s+/).filter(Boolean) : [];
	const exclude_tags = exclude_tags_raw ? exclude_tags_raw.split(/\s+/).filter(Boolean) : [];

	const page = parseInt(url.searchParams.get('page') ?? '0', 10) || 1;
	const allFilterSlugs = [...new Set([...include_tags, ...exclude_tags])];

	const [{ data }, tagMetaEntries] = await Promise.all([
		client.GET('/api/work/search', {
			fetch,
			params: {
				query: {
					query,
					tags: tags || undefined,
					order,
					published_from: published_from || undefined,
					published_to: published_to || undefined,
					published_md: published_md || undefined,
					origin: apiOrigin,
					include_tags: include_tags.length ? include_tags.join(' ') : undefined,
					exclude_tags: exclude_tags.length ? exclude_tags.join(' ') : undefined,
					limit: batch_size,
					offset: batch_size * (page - 1)
				}
			}
		}),
		Promise.all(
			allFilterSlugs.map(async (slug) => {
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
		query,
		query_tags: tags,
		sort,
		dir,
		published_from,
		published_to,
		published_md,
		date_mode,
		origin,
		include_tags,
		exclude_tags,
		filter_tag_meta,
		results: data,
		batch_size,
		head: {
			title: m.mild_loud_shad_enchant({
				type: m.mean_top_antelope_love(),
				name: m.grand_merry_fly_succeed()
			}),
			canonicalParams: ['tags', 'page'],
			noindex: !!(
				query ||
				rawSort ||
				rawDir ||
				published_from ||
				published_to ||
				published_md ||
				origin ||
				include_tags.length ||
				exclude_tags.length
			)
		}
	};
};
