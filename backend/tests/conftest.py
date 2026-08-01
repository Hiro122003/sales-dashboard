"""pytest の共通設定。

テストは data/rental.db を**読み取りだけ**する。書き換えないので、
load_excel.py で作ったDBをそのまま使ってよい。
"""

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from backend.app import config  # noqa: E402
from backend.app.db import get_connection  # noqa: E402
from backend.app.filters import Filters  # noqa: E402


@pytest.fixture(scope="session")
def conn():
    """DBへの接続。テスト全体で1つ使い回す。"""
    if not config.DB_PATH.exists():
        pytest.skip(
            f"DBがありません: {config.DB_PATH}\n"
            "先に `.\\.venv\\Scripts\\python backend\\scripts\\load_excel.py` を実行してください"
        )

    接続 = get_connection(config.DB_PATH)
    yield 接続
    接続.close()


@pytest.fixture
def 全データ():
    """絞り込みなしのフィルタ。既知の正解値と突き合わせるのはこの条件。"""
    return Filters()
