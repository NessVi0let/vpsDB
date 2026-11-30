import socket
from unittest.mock import MagicMock, patch

import pytest

from otodb.common import (
	fetch_thumbnail_bytes,
	fetch_thumbnail_mime_type,
	validate_public_http_url,
)
from otodb.models.enums import MimeType


def _mock_addrinfo(ip: str):
	family = socket.AF_INET6 if ':' in ip else socket.AF_INET
	sockaddr = (ip, 80, 0, 0) if family == socket.AF_INET6 else (ip, 80)
	return [(family, socket.SOCK_STREAM, 6, '', sockaddr)]


class TestThumbnailSecurity:
	@pytest.mark.parametrize(
		'url',
		[
			'file:///etc/passwd',
			'ftp://example.com/image.jpg',
			'javascript:alert(1)',
			'http://',
		],
	)
	def test_rejects_disallowed_schemes_and_empty_host(self, url):
		with pytest.raises(ValueError):
			validate_public_http_url(url)

	@pytest.mark.parametrize(
		'ip',
		[
			'127.0.0.1',
			'::1',
			'10.0.0.5',
			'172.18.0.2',
			'192.168.1.10',
			'169.254.169.254',
			'0.0.0.0',
			'::ffff:127.0.0.1',
		],
	)
	def test_rejects_non_public_resolved_ips(self, ip):
		with (
			patch('otodb.common.socket.getaddrinfo', return_value=_mock_addrinfo(ip)),
			pytest.raises(ValueError),
		):
			validate_public_http_url('https://internal.example/thumb.jpg')

	def test_accepts_public_http_url(self):
		with patch(
			'otodb.common.socket.getaddrinfo',
			return_value=_mock_addrinfo('93.184.216.34'),
		):
			assert (
				validate_public_http_url('https://example.com/thumb.jpg')
				== 'https://example.com/thumb.jpg'
			)

	def test_blocks_redirect_to_private_ip(self):
		redirect_resp = MagicMock()
		redirect_resp.status_code = 302
		redirect_resp.headers = {'Location': 'http://169.254.169.254/latest/meta-data/'}

		def fake_getaddrinfo(host, port, type=0):
			if host == 'public.example':
				return _mock_addrinfo('93.184.216.34')
			return _mock_addrinfo('169.254.169.254')

		with (
			patch('otodb.common.socket.getaddrinfo', side_effect=fake_getaddrinfo),
			patch('otodb.common.requests.get', return_value=redirect_resp) as mock_get,
		):
			with pytest.raises(ValueError):
				fetch_thumbnail_bytes('https://public.example/thumb.jpg')
			assert mock_get.call_count == 1
			redirect_resp.close.assert_called_once()

	def test_rejects_oversized_content_length(self):
		resp = MagicMock()
		resp.status_code = 200
		resp.headers = {'Content-Length': '9999'}
		resp.__enter__.return_value = resp
		resp.__exit__.return_value = None

		with (
			patch(
				'otodb.common.socket.getaddrinfo',
				return_value=_mock_addrinfo('93.184.216.34'),
			),
			patch('otodb.common.requests.get', return_value=resp),
			pytest.raises(ValueError, match='exceeds'),
		):
			fetch_thumbnail_bytes('https://example.com/big.jpg', max_bytes=1024)

	def test_rejects_oversized_stream_without_content_length(self):
		resp = MagicMock()
		resp.status_code = 200
		resp.headers = {}
		resp.iter_content.return_value = [b'a' * 600, b'b' * 600]
		resp.__enter__.return_value = resp
		resp.__exit__.return_value = None

		with (
			patch(
				'otodb.common.socket.getaddrinfo',
				return_value=_mock_addrinfo('93.184.216.34'),
			),
			patch('otodb.common.requests.get', return_value=resp),
			pytest.raises(ValueError, match='exceeds'),
		):
			fetch_thumbnail_bytes('https://example.com/stream.jpg', max_bytes=1024)

	def test_fetch_thumbnail_mime_and_bytes_succeed_for_public_image(self):
		resp = MagicMock()
		resp.status_code = 200
		resp.headers = {'Content-Type': 'image/jpeg', 'Content-Length': '12'}
		resp.iter_content.return_value = [b'hello ', b'image!']
		resp.__enter__.return_value = resp
		resp.__exit__.return_value = None

		with (
			patch(
				'otodb.common.socket.getaddrinfo',
				return_value=_mock_addrinfo('93.184.216.34'),
			),
			patch('otodb.common.requests.get', return_value=resp),
		):
			assert (
				fetch_thumbnail_mime_type('https://example.com/ok.jpg') == MimeType.JPEG
			)
			assert (
				fetch_thumbnail_bytes('https://example.com/ok.jpg', max_bytes=1024)
				== b'hello image!'
			)
