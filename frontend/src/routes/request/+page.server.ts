import client from '$lib/api.server';
import { m } from '$lib/paraglide/messages';
import { Status } from '$lib/schema';
import type { PageServerLoad } from './$types';

const BATCH_SIZE = 30;

const parseStatusParam = (raw: string | null): Status | undefined => {
	if (raw === 'pending' || raw === '0') return Status.Pending;
	if (raw === 'approved' || raw === '1') return Status.Approved;
	if (raw === 'delisted' || raw === '2') return Status.Delisted;
	return undefined;
};

export const load: PageServerLoad = async ({ fetch, url, locals }) => {
	const rawStatus = url.searchParams.get('status');
	const status = parseStatusParam(rawStatus);
	const mine = url.searchParams.get('mine') === '1' && Boolean(locals.user);
	const page = Math.max(1, Number(url.searchParams.get('page') || '1') || 1);

	const { data } = await client.GET('/api/request/list', {
		fetch,
		params: {
			query: {
				status,
				username: mine ? locals.user?.username : undefined,
				limit: BATCH_SIZE,
				offset: (page - 1) * BATCH_SIZE
			}
		}
	});

	return {
		results: data,
		status: status ?? null,
		mine,
		page,
		batchSize: BATCH_SIZE,
		head: {
			title: m.bulk_request_list_title()
		}
	};
};
