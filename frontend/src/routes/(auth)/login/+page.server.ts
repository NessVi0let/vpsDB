import { fail, redirect, type Actions } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';
import client, { forwardCookies, rawClient } from '$lib/api.server';
import { apiFail } from '$lib/errors';
import { m } from '$lib/paraglide/messages';
import { ErrorCode, OAuthProvider, OAuthStartRequestSchemaMode } from '$lib/schema';

const isOAuthProvider = (value: string): value is OAuthProvider =>
	value === OAuthProvider.google || value === OAuthProvider.discord;

export const load: PageServerLoad = async ({ cookies, fetch, locals, url }) => {
	if (locals.user) redirect(303, url.searchParams.get('from') ?? '/');

	const [{ response }, { data: oauthData }] = await Promise.all([
		client.GET('/api/auth/csrf', { fetch }),
		rawClient.GET('/api/auth/oauth/providers', { fetch })
	]);
	forwardCookies(cookies, response);

	return {
		head: { title: m.inner_stale_anteater_walk(), noindex: true },
		oauthProviders: oauthData?.providers ?? [],
		oauthError: url.searchParams.get('oauth_error'),
		from: url.searchParams.get('from') ?? ''
	};
};

export const actions = {
	login: async ({ cookies, request, fetch }) => {
		const data = await request.formData();
		const username = data.get('username') as string,
			password = data.get('password') as string,
			turnstile_token = (data.get('cf-turnstile-response') as string) || undefined;

		if (!username || !password) return fail(400, { username, missing: true });

		const { response, error: apiError } = await rawClient.POST('/api/auth/login', {
			fetch,
			body: { username, password, turnstile_token },
			headers: { 'X-CSRFToken': cookies.get('csrftoken') }
		});
		if (apiError) return apiFail(apiError, { username });
		forwardCookies(cookies, response);
	},
	oauth: async ({ cookies, request, fetch }) => {
		const formData = await request.formData();
		const provider = String(formData.get('provider') ?? '');
		const next = String(formData.get('next') ?? '').trim() || undefined;
		if (!isOAuthProvider(provider)) return apiFail({ code: ErrorCode.Oauth_Provider_Disabled });

		const {
			data,
			response,
			error: apiError
		} = await rawClient.POST('/api/auth/oauth/start', {
			fetch,
			body: { provider, mode: OAuthStartRequestSchemaMode.login, next },
			headers: { 'X-CSRFToken': cookies.get('csrftoken') }
		});
		if (apiError || !data) return apiFail(apiError ?? { code: -1 });
		forwardCookies(cookies, response);
		redirect(303, data.authorize_url);
	}
} satisfies Actions;
