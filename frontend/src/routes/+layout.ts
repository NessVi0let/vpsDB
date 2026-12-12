import { browser } from '$app/environment';
import client from '$lib/api';
import type { LayoutLoad } from './$types';

let currentCsrfToken: string | null = null;
let csrfMiddlewareRegistered = false;

export const load: LayoutLoad = ({ data }) => {
	if (browser) {
		currentCsrfToken = data?.user?.csrf ?? null;
		if (!csrfMiddlewareRegistered) {
			csrfMiddlewareRegistered = true;
			client.use({
				async onRequest({ request }) {
					if (currentCsrfToken) {
						request.headers.set('X-CSRFToken', currentCsrfToken);
					}
					return request;
				}
			});
		}
	}
	return data;
};
