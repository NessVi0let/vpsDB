"""Tests for optional-email registration and OAuth2 login/registration/connections."""

from urllib.parse import parse_qs, urlparse

import pytest
from django.core import mail
from django.core.cache import cache
from django.test import Client, override_settings

from otodb.account.models import Account, Invitation, SocialAccount
from otodb.api.common import ApiError
from otodb.api.oauth import (
	OAUTH_PENDING_SESSION_KEY,
	OAUTH_STATE_SESSION_KEY,
	sanitize_next_path,
)
from otodb.models.enums import ErrorCode, OAuthProvider


@pytest.fixture(autouse=True)
def clear_throttle_cache():
	cache.clear()
	yield
	cache.clear()


@pytest.mark.django_db
@override_settings(OTODB_INVITE_REQUIRED=False, OTODB_TURNSTILE_SECRET_KEY=None)
def test_register_without_email_allows_multiple_users(auth_client, monkeypatch):
	"""Multiple users can register with no email (stored as NULL, not empty string)."""
	monkeypatch.setattr('otodb.api.auth.login', lambda *a, **k: None)

	res1 = auth_client.post(
		'/register',
		json={'username': 'noemail1', 'password': 'a-strong-password-123'},
	)
	assert res1.status_code == 200

	res2 = auth_client.post(
		'/register',
		json={
			'username': 'noemail2',
			'password': 'a-strong-password-123',
			'email': '   ',
		},
	)
	assert res2.status_code == 200

	u1 = Account.objects.get(username='noemail1')
	u2 = Account.objects.get(username='noemail2')
	assert u1.email is None
	assert u2.email is None


@pytest.mark.django_db
@override_settings(OTODB_TURNSTILE_SECRET_KEY=None)
def test_password_reset_ignores_empty_email(auth_client):
	"""Empty email in password reset does not match accounts with NULL email."""
	Account.objects.create_user('noemail_reset', email=None, password='password12345')
	res = auth_client.put('/reset_password', json={'email': '   '})
	assert res.status_code == 200
	assert len(mail.outbox) == 0


@pytest.mark.django_db
@override_settings(
	OTODB_GOOGLE_CLIENT_ID='',
	OTODB_GOOGLE_CLIENT_SECRET='',
	OTODB_DISCORD_CLIENT_ID='',
	OTODB_DISCORD_CLIENT_SECRET='',
)
def test_oauth_providers_disabled_by_default(auth_client):
	"""When env vars are empty, providers list is empty and start fails gracefully."""
	res = auth_client.get('/oauth/providers')
	assert res.status_code == 200
	assert res.json() == {'providers': []}

	with pytest.raises(ApiError) as exc_info:
		auth_client.post('/oauth/start', json={'provider': 'google', 'mode': 'login'})
	assert exc_info.value.code == ErrorCode.OAUTH_PROVIDER_DISABLED


@pytest.mark.django_db
@override_settings(
	DEBUG=False,
	OTODB_FRONTEND_DOMAIN='vpsdb.example.com',
	OTODB_OAUTH_REDIRECT_BASE_URL='',
	OTODB_GOOGLE_CLIENT_ID='g-client-id',
	OTODB_GOOGLE_CLIENT_SECRET='g-secret',
	OTODB_DISCORD_CLIENT_ID='d-client-id',
	OTODB_DISCORD_CLIENT_SECRET='d-secret',
)
def test_oauth_start_minimal_scopes_and_pkce():
	"""Start endpoint builds minimal-scope PKCE authorize URLs and stores session state."""
	client = Client()
	res = client.get('/api/auth/oauth/providers')
	assert res.status_code == 200
	assert res.json() == {'providers': ['google', 'discord']}

	g_res = client.post(
		'/api/auth/oauth/start',
		data={'provider': 'google', 'mode': 'login', 'next': '/work'},
		content_type='application/json',
	)
	assert g_res.status_code == 200
	g_url = urlparse(g_res.json()['authorize_url'])
	g_qs = parse_qs(g_url.query)
	assert g_url.netloc == 'accounts.google.com'
	assert g_qs['scope'] == ['openid']
	assert g_qs['code_challenge_method'] == ['S256']
	assert g_qs['redirect_uri'] == [
		'https://vpsdb.example.com/api/auth/oauth/google/callback'
	]

	d_res = client.post(
		'/api/auth/oauth/start',
		data={'provider': 'discord', 'mode': 'login'},
		content_type='application/json',
	)
	assert d_res.status_code == 200
	d_url = urlparse(d_res.json()['authorize_url'])
	d_qs = parse_qs(d_url.query)
	assert d_url.netloc == 'discord.com'
	assert d_qs['scope'] == ['identify']
	assert d_qs['code_challenge_method'] == ['S256']
	assert d_qs['redirect_uri'] == [
		'https://vpsdb.example.com/api/auth/oauth/discord/callback'
	]


@pytest.mark.django_db
@override_settings(
	OTODB_INVITE_REQUIRED=False,
	OTODB_TURNSTILE_SECRET_KEY=None,
	OTODB_GOOGLE_CLIENT_ID='g-client-id',
	OTODB_GOOGLE_CLIENT_SECRET='g-secret',
)
def test_oauth_signup_login_and_banned_user_flow(monkeypatch):
	"""Full OAuth flow: new signup -> existing login -> banned account blocked."""
	monkeypatch.setattr(
		'otodb.api.oauth._exchange_code_for_uid',
		lambda **kwargs: 'google-sub-12345',
	)

	client = Client()
	start = client.post(
		'/api/auth/oauth/start',
		data={'provider': 'google', 'mode': 'login', 'next': '/work'},
		content_type='application/json',
	)
	assert start.status_code == 200
	state = client.session[OAUTH_STATE_SESSION_KEY]['state']

	# Bad state is rejected and consumes the stored state
	bad = client.get('/api/auth/oauth/google/callback?code=abc&state=wrong')
	assert bad.status_code == 302
	assert bad['Location'] == '/login?oauth_error=invalid_state'
	assert OAUTH_STATE_SESSION_KEY not in client.session

	# Valid start + callback redirects new user to /oauth/complete
	start = client.post(
		'/api/auth/oauth/start',
		data={'provider': 'google', 'mode': 'login', 'next': '/work'},
		content_type='application/json',
	)
	state = client.session[OAUTH_STATE_SESSION_KEY]['state']
	cb = client.get(f'/api/auth/oauth/google/callback?code=valid-code&state={state}')
	assert cb.status_code == 302
	assert cb['Location'] == '/oauth/complete'
	assert OAUTH_PENDING_SESSION_KEY in client.session

	pending = client.get('/api/auth/oauth/pending')
	assert pending.status_code == 200
	assert pending.json() == {'provider': 'google', 'invite_required': False}

	done = client.post(
		'/api/auth/oauth/complete',
		data={'username': 'oauth_user'},
		content_type='application/json',
	)
	assert done.status_code == 200
	assert done.json()['username'] == 'oauth_user'
	assert done.json()['next'] == '/work'

	user = Account.objects.get(username='oauth_user')
	assert user.email is None
	assert not user.has_usable_password()
	assert SocialAccount.objects.filter(
		user=user, provider=OAuthProvider.GOOGLE, provider_uid='google-sub-12345'
	).exists()

	# Existing user logs in directly via OAuth
	client2 = Client()
	client2.post(
		'/api/auth/oauth/start',
		data={'provider': 'google', 'mode': 'login', 'next': '/tag'},
		content_type='application/json',
	)
	state2 = client2.session[OAUTH_STATE_SESSION_KEY]['state']
	cb2 = client2.get(f'/api/auth/oauth/google/callback?code=valid-code&state={state2}')
	assert cb2.status_code == 302
	assert cb2['Location'] == '/tag'
	status_res = client2.get('/api/auth/status')
	assert status_res.status_code == 200
	assert status_res.json()['username'] == 'oauth_user'

	# Banned (is_active=False) user cannot log in or re-register with the same OAuth ID
	user.is_active = False
	user.save()
	client3 = Client()
	client3.post(
		'/api/auth/oauth/start',
		data={'provider': 'google', 'mode': 'login'},
		content_type='application/json',
	)
	state3 = client3.session[OAUTH_STATE_SESSION_KEY]['state']
	cb3 = client3.get(f'/api/auth/oauth/google/callback?code=valid-code&state={state3}')
	assert cb3.status_code == 302
	assert cb3['Location'] == '/login?oauth_error=account_banned'
	assert client3.get('/api/auth/status').status_code == 401


@pytest.mark.django_db
@override_settings(
	OTODB_INVITE_REQUIRED=True,
	OTODB_TURNSTILE_SECRET_KEY=None,
	OTODB_DISCORD_CLIENT_ID='d-id',
	OTODB_DISCORD_CLIENT_SECRET='d-secret',
)
def test_oauth_complete_respects_invite_required(editor, monkeypatch):
	"""OAuth signup enforces invitation codes when OTODB_INVITE_REQUIRED is True."""
	monkeypatch.setattr(
		'otodb.api.oauth._exchange_code_for_uid',
		lambda **kwargs: 'discord-uid-999',
	)
	invite = Invitation.objects.create(
		secret='oauth-invite-secret',
		level=Account.Levels.MEMBER,
		created_by=editor,
	)

	client = Client()
	client.post(
		'/api/auth/oauth/start',
		data={'provider': 'discord', 'mode': 'login'},
		content_type='application/json',
	)
	state = client.session[OAUTH_STATE_SESSION_KEY]['state']
	client.get(f'/api/auth/oauth/discord/callback?code=ok&state={state}')

	missing_invite = client.post(
		'/api/auth/oauth/complete',
		data={'username': 'discord_invited'},
		content_type='application/json',
	)
	assert missing_invite.status_code == 400
	assert missing_invite.json()['code'] == ErrorCode.VALIDATION_ERROR

	ok = client.post(
		'/api/auth/oauth/complete',
		data={'username': 'discord_invited', 'invite': 'oauth-invite-secret'},
		content_type='application/json',
	)
	assert ok.status_code == 200
	invite.refresh_from_db()
	assert invite.used_by.username == 'discord_invited'


@pytest.mark.django_db
@override_settings(
	OTODB_GOOGLE_CLIENT_ID='g-id',
	OTODB_GOOGLE_CLIENT_SECRET='g-secret',
	OTODB_DISCORD_CLIENT_ID='d-id',
	OTODB_DISCORD_CLIENT_SECRET='d-secret',
)
def test_oauth_connect_disconnect_lockout_and_restricted_guard(member, monkeypatch):
	"""Connect/disconnect guards prevent lockout and block restricted users from unlinking."""
	monkeypatch.setattr(
		'otodb.api.oauth._exchange_code_for_uid',
		lambda **kwargs: 'discord-connect-777',
	)

	client = Client()
	client.force_login(member)

	# Connect Discord to existing password-based member
	start = client.post(
		'/api/auth/oauth/start',
		data={'provider': 'discord', 'mode': 'connect'},
		content_type='application/json',
	)
	assert start.status_code == 200
	state = client.session[OAUTH_STATE_SESSION_KEY]['state']
	cb = client.get(f'/api/auth/oauth/discord/callback?code=ok&state={state}')
	assert cb.status_code == 302
	assert cb['Location'] == '/settings?oauth_connected=discord'

	conns = client.get('/api/auth/oauth/connections').json()
	assert conns['connected_providers'] == ['discord']
	assert conns['has_password'] is True
	assert conns['can_disconnect'] is True

	# Another user cannot steal the same Discord UID
	other = Account.objects.create_user('other_user', password='other_password_123')
	other_client = Client()
	other_client.force_login(other)
	other_client.post(
		'/api/auth/oauth/start',
		data={'provider': 'discord', 'mode': 'connect'},
		content_type='application/json',
	)
	other_state = other_client.session[OAUTH_STATE_SESSION_KEY]['state']
	other_cb = other_client.get(
		f'/api/auth/oauth/discord/callback?code=ok&state={other_state}'
	)
	assert other_cb.status_code == 302
	assert other_cb['Location'] == '/settings?oauth_error=already_linked'

	# Passwordless user cannot disconnect their last OAuth provider
	member.set_unusable_password()
	member.save()
	client.force_login(member)
	lockout = client.post(
		'/api/auth/oauth/disconnect',
		data={'provider': 'discord'},
		content_type='application/json',
	)
	assert lockout.status_code == 400
	assert lockout.json()['code'] == ErrorCode.OAUTH_LAST_AUTH_METHOD

	# Restricted user cannot disconnect even with a password
	member.set_password('restored_password_123')
	member.level = Account.Levels.RESTRICTED
	member.save()
	client.force_login(member)
	restricted_res = client.post(
		'/api/auth/oauth/disconnect',
		data={'provider': 'discord'},
		content_type='application/json',
	)
	assert restricted_res.status_code == 403
	assert restricted_res.json()['code'] == ErrorCode.OAUTH_DISCONNECT_FORBIDDEN

	# Normal member with a password can disconnect
	member.level = Account.Levels.MEMBER
	member.save()
	ok_res = client.post(
		'/api/auth/oauth/disconnect',
		data={'provider': 'discord'},
		content_type='application/json',
	)
	assert ok_res.status_code == 200
	assert ok_res.json()['connected_providers'] == []


def test_sanitize_next_path_prevents_open_redirect():
	assert sanitize_next_path('/work/123?chapter=2') == '/work/123?chapter=2'
	assert sanitize_next_path('https://evil.example/phish') == '/'
	assert sanitize_next_path('//evil.example/phish') == '/'
	assert sanitize_next_path('/\\evil.example') == '/'
	assert sanitize_next_path(None, fallback='/settings') == '/settings'
