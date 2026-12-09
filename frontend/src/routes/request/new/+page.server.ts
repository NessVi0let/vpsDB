import { rawClient } from '$lib/api.server';
import { apiFail } from '$lib/errors';
import { m } from '$lib/paraglide/messages';
import { userLevelGuard } from '$lib/route_guard';
import { Levels } from '$lib/schema';
import { redirect, type Actions } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = ({ locals, url }) => {
	userLevelGuard(locals.user, Levels.Member, url.pathname);
	const preFilledData = url.searchParams.get('pre_filled');
	return { preFilledData, head: { title: m.muddy_tough_swan_view() } };
};

export const actions = {
	default: async ({ request, fetch }) => {
		const data = await request.formData();
		const script = ((data.get('script') as string) ?? '').trim();
		const description = ((data.get('description') as string) ?? '').trim();
		const mode = (data.get('mode') as string) === 'advanced' ? 'advanced' : 'simple';

		const { data: request_id, error: apiError } = await rawClient.POST('/api/request/new', {
			fetch,
			body: { script, description }
		});
		if (apiError) {
			return apiFail(apiError, { script, description, mode });
		}
		redirect(303, `/request/${request_id}`);
	}
} satisfies Actions;
