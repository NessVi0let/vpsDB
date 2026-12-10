import { forwardCookies, rawClient } from '$lib/api.server';
import { apiFail } from '$lib/errors';
import { m } from '$lib/paraglide/messages';
import { ErrorCode, OAuthProvider, OAuthStartRequestSchemaMode } from '$lib/schema';
import { redirect, type Actions } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';

const isOAuthProvider = (value: string): value is OAuthProvider =>
	value === OAuthProvider.google || value === OAuthProvider.discord;

export const load: PageServerLoad = async ({ locals, fetch, url }) => {
	let oauthConnections = null;
	if (locals.user) {
		const { data } = await rawClient.GET('/api/auth/oauth/connections', { fetch });
		oauthConnections = data ?? null;
	}

	return {
		head: { title: m.flat_small_kitten_race(), noindex: true },
		oauthConnections,
		oauthError: url.searchParams.get('oauth_error'),
		oauthConnected: url.searchParams.get('oauth_connected')
	};
};

export const actions = {
	oauth_connect: async ({ cookies, request, fetch, locals }) => {
		if (!locals.user) redirect(303, '/login');
		const formData = await request.formData();
		const provider = String(formData.get('provider') ?? '');
		if (!isOAuthProvider(provider)) return apiFail({ code: ErrorCode.Oauth_Provider_Disabled });

		const {
			data,
			response,
			error: apiError
		} = await rawClient.POST('/api/auth/oauth/start', {
			fetch,
			body: { provider, mode: OAuthStartRequestSchemaMode.connect, next: '/settings' },
			headers: { 'X-CSRFToken': cookies.get('csrftoken') }
		});
		if (apiError || !data) return apiFail(apiError ?? { code: -1 });
		forwardCookies(cookies, response);
		redirect(303, data.authorize_url);
	},
	oauth_disconnect: async ({ cookies, request, fetch, locals }) => {
		if (!locals.user) redirect(303, '/login');
		const formData = await request.formData();
		const provider = String(formData.get('provider') ?? '');
		if (!isOAuthProvider(provider)) return apiFail({ code: ErrorCode.Oauth_Provider_Disabled });

		const { data, error: apiError } = await rawClient.POST('/api/auth/oauth/disconnect', {
			fetch,
			body: { provider },
			headers: { 'X-CSRFToken': cookies.get('csrftoken') }
		});
		if (apiError || !data) return apiFail(apiError ?? { code: -1 });
		return { disconnectedProvider: provider };
	}
} satisfies Actions;
