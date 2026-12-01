import client from '$lib/api.server';
import type { PageServerLoad } from './$types';
import { userLevelGuard } from '$lib/route_guard';
import { Levels, WorkRelationTypes, type components } from '$lib/schema';

export const load: PageServerLoad = async ({ fetch, params, locals, url, parent }) => {
	userLevelGuard(locals.user, Levels.Member, url.pathname);

	const [{ data: suggestions }, parentData] = await Promise.all([
		client.GET('/api/work/tag_suggestions', {
			fetch,
			params: { query: { work_id: params.work_id } }
		}),
		parent()
	]);

	if (suggestions) {
		suggestions.creator_tags = suggestions.creator_tags.filter(
			(t) =>
				!suggestions.new_tags.find((tt) => t.slug === tt.slug) &&
				!suggestions.source_tags.find((tt) => t.slug === tt.slug)
		);
	}

	const relatedIds = new Set<string>();
	for (const r of parentData.relations?.[0] ?? []) {
		if (r.relation === WorkRelationTypes.Respect) continue;
		const otherId = r.A_id === parentData.id ? r.B_id : r.A_id;
		if (otherId && otherId !== parentData.id) relatedIds.add(otherId);
	}
	for (const ch of parentData.chapters ?? []) {
		if (ch.linked_work_id && ch.linked_work_id !== parentData.id) {
			relatedIds.add(ch.linked_work_id);
		}
	}

	const relatedWorkDetails: Record<string, components['schemas']['WorkSchema']> = {};
	const idsToFetch = [...relatedIds].slice(0, 20);
	const fetched = await Promise.all(
		idsToFetch.map((work_id) =>
			client
				.GET('/api/work/work', { fetch, params: { query: { work_id } } })
				.then(({ data }) => (data ? ([work_id, data] as const) : null))
				.catch(() => null)
		)
	);
	for (const entry of fetched) {
		if (entry) relatedWorkDetails[entry[0]] = entry[1];
	}

	return { suggestions, relatedWorkDetails };
};
