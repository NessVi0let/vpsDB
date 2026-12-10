import base64
import hashlib
import hmac
import logging
import secrets
import time
from dataclasses import dataclass
from typing import Annotated, Literal
from urllib.parse import urlencode

import requests
from django.conf import settings
from django.contrib.auth import login
from django.db import IntegrityError, transaction
from django.http import HttpRequest, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.utils import timezone
from ninja import Router, Schema
from ninja.security import django_auth
from ninja.throttling import AnonRateThrottle
from pydantic import StringConstraints

from otodb.account.models import Account, Invitation, SocialAccount
from otodb.models.enums import ErrorCode, OAuthProvider

from .common import ApiError, AuthedHttpRequest, Error, OtodbID

logger = logging.getLogger(__name__)

oauth_router = Router()


class OAuthStartThrottle(AnonRateThrottle):
	scope = 'oauth_start'


class OAuthCompleteThrottle(AnonRateThrottle):
	scope = 'oauth_complete'


OAUTH_STATE_SESSION_KEY = '_otodb_oauth_state'
OAUTH_PENDING_SESSION_KEY = '_otodb_oauth_pending_signup'
OAUTH_TTL_SECONDS = 600  # 10 minutes
OAUTH_HTTP_TIMEOUT_SECONDS = 10


@dataclass(frozen=True)
class OAuthProviderConfig:
	provider: OAuthProvider
	client_id_setting: str
	client_secret_setting: str
	authorize_url: str
	token_url: str
	userinfo_url: str
	scope: str
	uid_field: str
	extra_authorize_params: tuple[tuple[str, str], ...] = ()


PROVIDER_CONFIGS: dict[OAuthProvider, OAuthProviderConfig] = {
	OAuthProvider.GOOGLE: OAuthProviderConfig(
		provider=OAuthProvider.GOOGLE,
		client_id_setting='OTODB_GOOGLE_CLIENT_ID',
		client_secret_setting='OTODB_GOOGLE_CLIENT_SECRET',
		authorize_url='https://accounts.google.com/o/oauth2/v2/auth',
		token_url='https://oauth2.googleapis.com/token',
		userinfo_url='https://openidconnect.googleapis.com/v1/userinfo',
		scope='openid',
		uid_field='sub',
		extra_authorize_params=(('prompt', 'select_account'),),
	),
	OAuthProvider.DISCORD: OAuthProviderConfig(
		provider=OAuthProvider.DISCORD,
		client_id_setting='OTODB_DISCORD_CLIENT_ID',
		client_secret_setting='OTODB_DISCORD_CLIENT_SECRET',
		authorize_url='https://discord.com/oauth2/authorize',
		token_url='https://discord.com/api/oauth2/token',
		userinfo_url='https://discord.com/api/users/@me',
		scope='identify',
		uid_field='id',
	),
}


def get_provider_credentials(provider: OAuthProvider) -> tuple[str, str] | None:
	cfg = PROVIDER_CONFIGS.get(provider)
	if cfg is None:
		return None
	client_id = (getattr(settings, cfg.client_id_setting, '') or '').strip()
	client_secret = (getattr(settings, cfg.client_secret_setting, '') or '').strip()
	if not client_id or not client_secret:
		return None
	return client_id, client_secret


def get_enabled_providers() -> list[OAuthProvider]:
	return [
		provider
		for provider in (OAuthProvider.GOOGLE, OAuthProvider.DISCORD)
		if get_provider_credentials(provider) is not None
	]


def sanitize_next_path(next_path: str | None, fallback: str = '/') -> str:
	if not next_path:
		return fallback
	candidate = next_path.strip()
	if (
		not candidate.startswith('/')
		or candidate.startswith('//')
		or '\\' in candidate
		or any(ord(c) < 0x20 for c in candidate)
	):
		return fallback
	return candidate


def _pkce_challenge(verifier: str) -> str:
	digest = hashlib.sha256(verifier.encode('ascii')).digest()
	return base64.urlsafe_b64encode(digest).rstrip(b'=').decode('ascii')


def build_callback_uri(request: HttpRequest, provider: OAuthProvider) -> str:
	path = f'/api/auth/oauth/{provider.value}/callback'
	base_override = (
		getattr(settings, 'OTODB_OAUTH_REDIRECT_BASE_URL', '') or ''
	).strip()
	if base_override:
		return f'{base_override.rstrip("/")}{path}'

	frontend_domain = (getattr(settings, 'OTODB_FRONTEND_DOMAIN', '') or '').strip()
	if frontend_domain:
		use_https = (
			not settings.DEBUG
			or bool(getattr(settings, 'OTODB_SECURE_COOKIES', False))
			or request.is_secure()
		)
		scheme = 'https' if use_https else 'http'
		return f'{scheme}://{frontend_domain}{path}'

	host = request.get_host()
	if host and not host.startswith('backend:'):
		return request.build_absolute_uri(path)
	return f'http://localhost{path}'


def _is_restricted_or_banned(user: Account) -> bool:
	return (not user.is_active) or user.level <= Account.Levels.RESTRICTED


def _exchange_code_for_uid(
	cfg: OAuthProviderConfig,
	client_id: str,
	client_secret: str,
	code: str,
	code_verifier: str,
	redirect_uri: str,
) -> str:
	"""Exchange an authorization code for a provider UID without persisting any tokens."""
	token_resp = requests.post(
		cfg.token_url,
		data={
			'grant_type': 'authorization_code',
			'code': code,
			'redirect_uri': redirect_uri,
			'client_id': client_id,
			'client_secret': client_secret,
			'code_verifier': code_verifier,
		},
		headers={'Accept': 'application/json'},
		timeout=OAUTH_HTTP_TIMEOUT_SECONDS,
	)
	token_resp.raise_for_status()
	token_payload = token_resp.json()
	access_token = token_payload.get('access_token')
	if not isinstance(access_token, str) or not access_token:
		raise ValueError('OAuth token response missing access_token')

	userinfo_resp = requests.get(
		cfg.userinfo_url,
		headers={
			'Authorization': f'Bearer {access_token}',
			'Accept': 'application/json',
		},
		timeout=OAUTH_HTTP_TIMEOUT_SECONDS,
	)
	userinfo_resp.raise_for_status()
	userinfo = userinfo_resp.json()
	uid = userinfo.get(cfg.uid_field)
	if uid is None or str(uid).strip() == '':
		raise ValueError(f'OAuth userinfo response missing {cfg.uid_field}')
	return str(uid).strip()


def _build_connections_payload(user: Account) -> dict:
	connected = list(
		SocialAccount.objects.filter(user=user)
		.order_by('created_at')
		.values_list('provider', flat=True)
	)
	has_password = user.has_usable_password()
	is_restricted = _is_restricted_or_banned(user)
	can_disconnect = (not is_restricted) and (has_password or len(connected) > 1)
	return {
		'enabled_providers': get_enabled_providers(),
		'connected_providers': connected,
		'has_password': has_password,
		'can_disconnect': can_disconnect,
		'is_restricted': is_restricted,
	}


class OAuthProvidersSchema(Schema):
	providers: list[OAuthProvider]


class OAuthStartRequestSchema(Schema):
	provider: OAuthProvider
	mode: Literal['login', 'connect'] = 'login'
	next: str | None = None


class OAuthStartResponseSchema(Schema):
	authorize_url: str


class OAuthPendingSchema(Schema):
	provider: OAuthProvider
	invite_required: bool


class OAuthCompleteRequestSchema(Schema):
	username: Annotated[str, StringConstraints(strip_whitespace=True)]
	invite: Annotated[str, StringConstraints(strip_whitespace=True)] | None = None
	turnstile_token: str | None = None


class OAuthCompleteResponseSchema(Schema):
	user_id: OtodbID
	username: str
	next: str


class OAuthConnectionsSchema(Schema):
	enabled_providers: list[OAuthProvider]
	connected_providers: list[OAuthProvider]
	has_password: bool
	can_disconnect: bool
	is_restricted: bool


class OAuthDisconnectRequestSchema(Schema):
	provider: OAuthProvider


@oauth_router.get('/providers', response=OAuthProvidersSchema)
def list_oauth_providers(request: HttpRequest):
	return {'providers': get_enabled_providers()}


@oauth_router.post(
	'/start',
	throttle=[OAuthStartThrottle('20/m')],
	response={
		200: OAuthStartResponseSchema,
		400: Error,
		401: Error,
		403: Error,
		409: Error,
	},
)
def start_oauth(request: HttpRequest, body: OAuthStartRequestSchema):
	creds = get_provider_credentials(body.provider)
	if creds is None:
		raise ApiError(400, ErrorCode.OAUTH_PROVIDER_DISABLED)

	client_id, _ = creds
	cfg = PROVIDER_CONFIGS[body.provider]
	user_id: int | None = None

	if body.mode == 'connect':
		if not request.user.is_authenticated:
			raise ApiError(401, ErrorCode.NOT_LOGGED_IN)
		if _is_restricted_or_banned(request.user):
			raise ApiError(403, ErrorCode.OAUTH_DISCONNECT_FORBIDDEN)
		if SocialAccount.objects.filter(
			user=request.user, provider=body.provider
		).exists():
			raise ApiError(409, ErrorCode.OAUTH_ALREADY_LINKED)
		user_id = request.user.pk

	state = secrets.token_urlsafe(32)
	code_verifier = secrets.token_urlsafe(64)
	redirect_uri = build_callback_uri(request, body.provider)
	safe_next = sanitize_next_path(
		body.next, fallback='/settings' if body.mode == 'connect' else '/'
	)

	request.session[OAUTH_STATE_SESSION_KEY] = {
		'state': state,
		'provider': body.provider.value,
		'mode': body.mode,
		'code_verifier': code_verifier,
		'redirect_uri': redirect_uri,
		'next': safe_next,
		'user_id': user_id,
		'created_at': int(time.time()),
	}

	params: list[tuple[str, str]] = [
		('client_id', client_id),
		('redirect_uri', redirect_uri),
		('response_type', 'code'),
		('scope', cfg.scope),
		('state', state),
		('code_challenge', _pkce_challenge(code_verifier)),
		('code_challenge_method', 'S256'),
		*cfg.extra_authorize_params,
	]
	authorize_url = f'{cfg.authorize_url}?{urlencode(params)}'
	return {'authorize_url': authorize_url}


@oauth_router.get('/{provider}/callback')
def oauth_callback(
	request: HttpRequest,
	provider: OAuthProvider,
	code: str | None = None,
	state: str | None = None,
	error: str | None = None,
):
	saved = request.session.pop(OAUTH_STATE_SESSION_KEY, None)
	mode = saved.get('mode') if isinstance(saved, dict) else 'login'
	error_base = '/settings' if mode == 'connect' else '/login'

	def _error_redirect(reason: str) -> HttpResponseRedirect:
		return HttpResponseRedirect(
			f'{error_base}?{urlencode({"oauth_error": reason})}'
		)

	if not isinstance(saved, dict):
		return _error_redirect('invalid_state')

	created_at = saved.get('created_at', 0)
	if (
		saved.get('provider') != provider.value
		or not isinstance(created_at, int)
		or (time.time() - created_at) > OAUTH_TTL_SECONDS
		or not state
		or not isinstance(saved.get('state'), str)
		or not hmac.compare_digest(saved['state'], state)
	):
		return _error_redirect('invalid_state')

	if error or not code:
		return _error_redirect('cancelled')

	creds = get_provider_credentials(provider)
	if creds is None:
		return _error_redirect('provider_disabled')

	client_id, client_secret = creds
	cfg = PROVIDER_CONFIGS[provider]
	try:
		provider_uid = _exchange_code_for_uid(
			cfg=cfg,
			client_id=client_id,
			client_secret=client_secret,
			code=code,
			code_verifier=saved['code_verifier'],
			redirect_uri=saved['redirect_uri'],
		)
	except Exception:
		logger.exception('OAuth token/userinfo exchange failed for %s', provider.value)
		return _error_redirect('provider_error')

	safe_next = sanitize_next_path(saved.get('next'), fallback='/')

	if mode == 'connect':
		if not request.user.is_authenticated or request.user.pk != saved.get('user_id'):
			return _error_redirect('invalid_state')
		if _is_restricted_or_banned(request.user):
			return _error_redirect('account_banned')
		if SocialAccount.objects.filter(
			provider=provider, provider_uid=provider_uid
		).exists():
			return _error_redirect('already_linked')
		try:
			SocialAccount.objects.create(
				user=request.user,
				provider=provider,
				provider_uid=provider_uid,
			)
		except IntegrityError:
			return _error_redirect('already_linked')
		return HttpResponseRedirect(
			f'/settings?{urlencode({"oauth_connected": provider.value})}'
		)

	existing = (
		SocialAccount.objects.select_related('user')
		.filter(provider=provider, provider_uid=provider_uid)
		.first()
	)
	if existing is not None:
		if not existing.user.is_active:
			return _error_redirect('account_banned')
		login(
			request,
			existing.user,
			backend='django.contrib.auth.backends.ModelBackend',
		)
		return HttpResponseRedirect(safe_next)

	request.session[OAUTH_PENDING_SESSION_KEY] = {
		'provider': provider.value,
		'provider_uid': provider_uid,
		'next': safe_next,
		'created_at': int(time.time()),
	}
	return HttpResponseRedirect('/oauth/complete')


def _get_valid_pending_signup(request: HttpRequest) -> dict | None:
	pending = request.session.get(OAUTH_PENDING_SESSION_KEY)
	if not isinstance(pending, dict):
		return None
	created_at = pending.get('created_at', 0)
	if (
		not isinstance(created_at, int)
		or (time.time() - created_at) > OAUTH_TTL_SECONDS
		or pending.get('provider') not in OAuthProvider.values
		or not pending.get('provider_uid')
	):
		request.session.pop(OAUTH_PENDING_SESSION_KEY, None)
		return None
	return pending


@oauth_router.get('/pending', response={200: OAuthPendingSchema, 404: Error})
def get_pending_oauth_signup(request: HttpRequest):
	pending = _get_valid_pending_signup(request)
	if pending is None:
		raise ApiError(404, ErrorCode.OAUTH_PENDING_EXPIRED)
	return {
		'provider': OAuthProvider(pending['provider']),
		'invite_required': settings.OTODB_INVITE_REQUIRED,
	}


@oauth_router.post(
	'/complete',
	throttle=[OAuthCompleteThrottle('5/h')],
	response={200: OAuthCompleteResponseSchema, 400: Error, 409: Error},
)
def complete_oauth_signup(request: HttpRequest, body: OAuthCompleteRequestSchema):
	from .auth import verify_turnstile

	verify_turnstile(request, body.turnstile_token, 'register')

	pending = _get_valid_pending_signup(request)
	if pending is None:
		raise ApiError(400, ErrorCode.OAUTH_PENDING_EXPIRED)

	provider = OAuthProvider(pending['provider'])
	provider_uid = pending['provider_uid']
	safe_next = sanitize_next_path(pending.get('next'), fallback='/')

	if settings.OTODB_INVITE_REQUIRED:
		if not body.invite:
			raise ApiError(400, ErrorCode.VALIDATION_ERROR)
		invite_res = get_object_or_404(
			Invitation, secret=body.invite, used_by__isnull=True
		)
		level = invite_res.level
	else:
		invite_res = None
		level = Account.Levels.MEMBER

	try:
		with transaction.atomic():
			if SocialAccount.objects.filter(
				provider=provider, provider_uid=provider_uid
			).exists():
				raise ApiError(409, ErrorCode.OAUTH_ALREADY_LINKED)
			user = Account.objects.create_user(
				body.username, email=None, password=None, level=level
			)
			SocialAccount.objects.create(
				user=user, provider=provider, provider_uid=provider_uid
			)
			if invite_res is not None:
				invite_res.used_by = user
				invite_res.used_at = timezone.now()
				invite_res.save()
	except ApiError:
		raise
	except IntegrityError:
		raise ApiError(409, ErrorCode.USERNAME_TAKEN)
	except ValueError:
		raise ApiError(400, ErrorCode.VALIDATION_ERROR)

	request.session.pop(OAUTH_PENDING_SESSION_KEY, None)
	login(request, user, backend='django.contrib.auth.backends.ModelBackend')
	return {'user_id': user.id, 'username': user.username, 'next': safe_next}


@oauth_router.get(
	'/connections',
	auth=django_auth,
	response=OAuthConnectionsSchema,
)
def get_oauth_connections(request: AuthedHttpRequest):
	return _build_connections_payload(request.user)


@oauth_router.post(
	'/disconnect',
	auth=django_auth,
	response={200: OAuthConnectionsSchema, 400: Error, 403: Error},
)
def disconnect_oauth(request: AuthedHttpRequest, body: OAuthDisconnectRequestSchema):
	user = request.user
	if _is_restricted_or_banned(user):
		raise ApiError(403, ErrorCode.OAUTH_DISCONNECT_FORBIDDEN)

	existing = SocialAccount.objects.filter(user=user, provider=body.provider).first()
	if existing is None:
		return _build_connections_payload(user)

	remaining_count = SocialAccount.objects.filter(user=user).count() - 1
	if not user.has_usable_password() and remaining_count <= 0:
		raise ApiError(400, ErrorCode.OAUTH_LAST_AUTH_METHOD)

	existing.delete()
	return _build_connections_payload(user)
