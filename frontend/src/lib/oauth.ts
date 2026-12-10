import { m } from '$lib/paraglide/messages.js';
import { OAuthProvider } from '$lib/schema';

export function getOAuthProviderName(provider: OAuthProvider | string): string {
	switch (provider) {
		case OAuthProvider.google:
			return m.oauth_provider_google();
		case OAuthProvider.discord:
			return m.oauth_provider_discord();
		default:
			return provider;
	}
}

export function getOAuthErrorMessage(code: string | null | undefined): string | null {
	switch (code) {
		case 'invalid_state':
			return m.oauth_error_invalid_state();
		case 'cancelled':
			return m.oauth_error_cancelled();
		case 'provider_disabled':
			return m.oauth_error_provider_disabled();
		case 'provider_error':
			return m.oauth_error_provider_error();
		case 'account_banned':
			return m.oauth_error_account_banned();
		case 'already_linked':
			return m.oauth_error_already_linked();
		default:
			return null;
	}
}
