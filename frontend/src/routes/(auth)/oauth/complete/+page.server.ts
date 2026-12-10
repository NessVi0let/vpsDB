import client, { forwardCookies, rawClient } from '$lib/api.server';
import { apiFail } from '$lib/errors';
import { m } from '$lib/paraglide/messages.js';
import { fail, redirect, type Actions } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ cookies, fetch, locals }) => {
	if (locals.user) redirect(303, '/');

	const [{ response: csrfRes }, { data: pending, error: pendingError }] = await Promise.all([
		client.GET('/api/auth/csrf', { fetch }),
		rawClient.GET('/api/auth/oauth/pending', { fetch })
	]);
	forwardCookies(cookies, csrfRes);

	if (pendingError || !pending) {
		redirect(303, '/login?oauth_error=invalid_state');
	}

	return {
		head: { title: m.oauth_complete_title(), noindex: true },
		provider: pending.provider,
		inviteRequired: pending.invite_required
	};
};

export const actions = {
	default: async ({ cookies, request, fetch }) => {
		const formData = await request.formData();
		const username = String(formData.get('username') ?? '').trim();
		const invite = String(formData.get('invite') ?? '').trim() || undefined;
		const turnstile_token = (formData.get('cf-turnstile-response') as string) || undefined;

		if (!username) return fail(400, { username, missing: true });

		const {
			data,
			response,
			error: apiError
		} = await rawClient.POST('/api/auth/oauth/complete', {
			fetch,
			body: { username, invite, turnstile_token },
			headers: { 'X-CSRFToken': cookies.get('csrftoken') }
		});
		if (apiError || !data) return apiFail(apiError ?? { code: -1 }, { username });

		forwardCookies(cookies, response);
		redirect(303, data.next || '/');
	}
} satisfies Actions;
