# Backend AGENTS.md

`backend/` 配下を変更する際のルールと手順。

## 技術スタック

- **Python 3.15+**（`uv` 管理）
- **Django 6** + **Django Ninja** / **Litestar** + **Granian**
- **DB / キャッシュ**: PostgreSQL 17 / Valkey
- **フォーマット / リント / テスト**: Ruff（single quote・タブインデント、`pyproject.toml` 準拠）/ pytest

## Docker Desktop 環境でのコマンド実行

ホストに `uv` が入っていない環境では、Docker コンテナ経由で実行する（ホストに `uv` がある場合は直接 `uvx ruff ...` / `uv run ...` でも可）。

```powershell
# マイグレーション作成・適用（稼働中コンテナ）
docker compose exec backend python manage.py makemigrations
docker compose exec backend python manage.py migrate

# OpenAPI スキーマの再生成（API 変更時・リポジトリルートから実行）
docker compose exec -T backend python manage.py openapi_schema > backend/openapi.json

# Ruff フォーマット・リント（リポジトリルートから実行）
docker run --rm -v "${PWD}/backend:/app" -w /app ghcr.io/astral-sh/uv:python3.15-bookworm-slim uvx ruff format
docker run --rm -v "${PWD}/backend:/app" -w /app ghcr.io/astral-sh/uv:python3.15-bookworm-slim uvx ruff check

# バックエンドイメージのビルド確認
docker compose build backend
```

> [!NOTE]
> `backend/Dockerfile` は本番向けに `uv sync --no-dev` でビルドされているため、稼働中コンテナ内に `pytest` は含まれない。テストを実行する場合は dev 依存を含めた `uv run pytest` 環境（または `uv` コンテナ上で `uv sync --frozen && uv run pytest`）を使用する。

## 変更時の必須チェック

バックエンドのコードを変更したら、コミットや完了報告の前に以下を確認する:

1. **Format**: `ruff format`（インデントはタブ、文字列はシングルクォート）
2. **Lint**: `ruff check`
3. **Migration**: Django モデルを変更した場合は `makemigrations` でマイグレーションを作成する
4. **OpenAPI 更新**: API エンドポイントやスキーマを変更した場合は `backend/openapi.json` を再生成し、必要に応じてフロントエンドの `src/lib/schema.ts` も更新する
5. **Test**: 変更箇所に関連する `pytest` または `docker compose build backend` / 動作確認を行う

## 境界・注意点

- `.env` を編集しない。
- `patches/` によるパッチ適用対象（`yt-dlp` 等）に関わる変更時は、`backend/Dockerfile` のビルド処理との整合性を確認する。
