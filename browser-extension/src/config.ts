// TODO: 本番ドメイン決定後に、このデフォルト値（および public/manifest.json の
// matches / host_permissions）を実際の vpsDB ドメインへ置き換えてください。
// ビルド時に環境変数 VITE_VPSDB_ORIGIN で上書きすることもできます。
export const VPSDB_ORIGIN = (
	import.meta.env.VITE_VPSDB_ORIGIN || 'https://vpsdb.example.com'
).replace(/\/+$/, '');

export const VPSDB_API = `${VPSDB_ORIGIN}/api`;
