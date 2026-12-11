# vpsDB（ボ対データベース）

[otoDB](https://github.com/otoDB/otoDB) をフォークし、ボイパ対決コミュニティ向けに改変したデータベースプロジェクトです。

- **ソースコード (vpsDB):** https://github.com/NessVi0let/vpsDB
- **元のプロジェクト (otoDB):** https://github.com/otoDB/otoDB
- **ライセンス:** GNU Affero General Public License v3.0 (AGPL-3.0) — 詳細は [LICENSE](./LICENSE) を参照してください。

## Docker Compose でのセットアップ

1. サンプル設定ファイルをコピーして環境に合わせて編集します。

   ```bash
   cp .env.example .env
   cp Caddyfile.example Caddyfile
   cp postgresql.conf.example postgresql.conf
   touch cookies.txt
   ```

2. `.env` の `OTODB_DB_PASSWORD`、`OTODB_SECRET_KEY`、`INTERNAL_API_SECRET`、ドメイン設定（`OTODB_ALLOWED_HOSTS` / `OTODB_CSRF_TRUSTED_ORIGINS` / `OTODB_FRONTEND_DOMAIN`）を設定します。
   ローカル検証（`http://localhost`）の場合は `Caddyfile` のサイトアドレスを `:80` に変更してください。

3. コンテナをビルドして起動します。

   ```bash
   docker compose up -d --build
   ```

各コンポーネントの詳細については [backend/README.md](./backend/README.md) と [frontend/README.md](./frontend/README.md) を参照してください。VS Code を使用する場合は [otodb.code-workspace](./otodb.code-workspace) も利用できます。

## 外部アセット・クレジット

以下の静的画像ファイルは外部配布素材を使用しており、AGPL-3.0 ライセンスの対象外です（利用・再配布にあたっては各配布元のライセンスに従ってください）：

- `frontend/static/thumb.png`: [Apple Vectors by Vecteezy](https://www.vecteezy.com/free-vector/apple)（作者: Halima Bibi / [素材ページ](https://www.vecteezy.com/vector-art/68472501-apple-illustration-on-white-background) / Vecteezy Free License）
- `frontend/static/favicon.png`: [Sprite AI](https://www.sprite-ai.art/gallery/detailed-red-apple-sprite-007a)（Detailed Red Apple Sprite / Gallery License）
