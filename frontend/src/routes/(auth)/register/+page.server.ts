import client, { forwardCookies, rawClient } from '$lib/api.server';
import { apiFail } from '$lib/errors';
import { m } from '$lib/paraglide/messages.js';
import { ErrorCode, OAuthProvider, OAuthStartRequestSchemaMode } from '$lib/schema';
import { env } from '$env/dynamic/private';
import { fail, redirect, type Actions } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';

const inviteRequired = () => env.OTODB_INVITE_REQUIRED?.toLowerCase() === 'true';
const isOAuthProvider = (value: string): value is OAuthProvider =>
	value === OAuthProvider.google || value === OAuthProvider.discord;

export const load: PageServerLoad = async ({ cookies, fetch, locals }) => {
	if (locals.user) redirect(303, '/');

	const [{ response }, { data: oauthData }] = await Promise.all([
		client.GET('/api/auth/csrf', { fetch }),
		rawClient.GET('/api/auth/oauth/providers', { fetch })
	]);
	forwardCookies(cookies, response);
	return {
		head: { title: m.blue_whole_camel_type(), noindex: true },
		inviteRequired: inviteRequired(),
		oauthProviders: oauthData?.providers ?? []
	};
};

export const actions = {
	register: async ({ cookies, request, fetch }) => {
		const data = await request.formData();
		const username = String(data.get('username') ?? ''),
			email = String(data.get('email') ?? '').trim(),
			password = String(data.get('password') ?? ''),
			confirm = String(data.get('confirm') ?? ''),
			turnstile_token = (data.get('cf-turnstile-response') as string) || undefined;
		const invite = inviteRequired() ? ((data.get('invite') as string) ?? undefined) : undefined;

		if (!username || !password || !confirm) return fail(400, { username, email, missing: true });
		else if (password !== confirm) return fail(400, { username, email, mismatch: true });

		const { response, error: apiError } = await rawClient.POST('/api/auth/register', {
			body: { username, password, email: email || undefined, invite, turnstile_token },
			headers: { 'X-CSRFToken': cookies.get('csrftoken') },
			fetch
		});

		if (apiError) return apiFail(apiError, { username, email });

		forwardCookies(cookies, response);
	},
	oauth: async ({ cookies, request, fetch }) => {
		const formData = await request.formData();
		const provider = String(formData.get('provider') ?? '');
		if (!isOAuthProvider(provider)) return apiFail({ code: ErrorCode.Oauth_Provider_Disabled });

		const {
			data,
			response,
			error: apiError
		} = await rawClient.POST('/api/auth/oauth/start', {
			fetch,
			body: { provider, mode: OAuthStartRequestSchemaMode.login },
			headers: { 'X-CSRFToken': cookies.get('csrftoken') }
		});
		if (apiError || !data) return apiFail(apiError ?? { code: -1 });
		forwardCookies(cookies, response);
		redirect(303, data.authorize_url);
	}
} satisfies Actions;
