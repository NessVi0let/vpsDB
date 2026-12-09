import type { PageServerLoad } from './$types';
import client from '$lib/api.server';
import { userLevelGuard } from '$lib/route_guard';
import { Levels, ModQueueCategory, Status } from '$lib/schema';

const tabToCategory: Record<string, ModQueueCategory | undefined> = {
	pending: ModQueueCategory.Pending,
	flagged: ModQueueCategory.Flagged,
	appealed: ModQueueCategory.Appealed
};

export const load: PageServerLoad = async ({ fetch, locals, url }) => {
	userLevelGuard(locals.user, Levels.Editor, url.pathname);

	type Tabs = 'all' | 'pending' | 'flagged' | 'appealed' | 'sources' | 'requests';
	const tabs = ['all', 'pending', 'flagged', 'appealed', 'sources', 'requests'];
	const rawTab = url.searchParams.get('tab') || 'all';
	const tab = (tabs.includes(rawTab) ? rawTab : 'all') as Tabs;
	const page = +(url.searchParams.get('page') || '1');
	const cts = client.GET('/api/work/queue_stats', { fetch });

	if (tab === 'requests') {
		const [{ data: counts }, { data: requests }] = await Promise.all([
			cts,
			client.GET('/api/request/list', {
				fetch,
				params: {
					query: { status: Status.Pending, limit: 30, offset: (page - 1) * 30 }
				}
			})
		]);
		return {
			counts,
			pendingRequestCount: requests?.count ?? 0,
			tab,
			page,
			sources: null,
			queue: null,
			requests,
			batchSize: 30
		};
	}

	const pendingReqsCountPromise = client.GET('/api/request/list', {
		fetch,
		params: { query: { status: Status.Pending, limit: 1 } }
	});

	if (tab === 'sources') {
		const [{ data: counts }, { data: sources }, { data: pendingReqs }] = await Promise.all([
			cts,
			client.GET('/api/upload/list', {
				fetch,
				params: { query: { is_pending: true, limit: 30, offset: (page - 1) * 30 } }
			}),
			pendingReqsCountPromise
		]);
		return {
			counts,
			pendingRequestCount: pendingReqs?.count ?? 0,
			tab,
			page,
			sources,
			queue: null,
			requests: null,
			batchSize: 30
		};
	} else {
		const [{ data: counts }, { data: queue }, { data: pendingReqs }] = await Promise.all([
			cts,
			client.GET('/api/work/queue', {
				fetch,
				params: {
					query: {
						category: tabToCategory[tab],
						limit: 30,
						offset: (page - 1) * 30
					}
				}
			}),
			pendingReqsCountPromise
		]);
		return {
			tab,
			queue,
			sources: null,
			requests: null,
			batchSize: 30,
			counts,
			pendingRequestCount: pendingReqs?.count ?? 0
		};
	}
};
