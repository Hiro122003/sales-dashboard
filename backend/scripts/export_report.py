"""PowerPointレポートをCLIから生成する。

    .\\.venv\\Scripts\\python backend\\scripts\\export_report.py

FastAPI のダウンロードと**同じ関数** (services/report.py) を呼ぶ。
CLIと画面でレポートの内容が食い違わないようにするため。

出力先はキャッシュ (data/cache/report.pptx)。
`--out` を付けると好きな場所にも書き出せる。
"""

import argparse
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from backend.app import config  # noqa: E402
from backend.app.db import get_connection  # noqa: E402
from backend.app.services import report as report_service  # noqa: E402


def main():
    パーサ = argparse.ArgumentParser(description="PowerPointレポートを生成する")
    パーサ.add_argument("--out", help="追加の出力先 (省略するとキャッシュのみ)")
    引数 = パーサ.parse_args()

    if not config.DB_PATH.exists():
        print(f"[NG] DBがありません: {config.DB_PATH}")
        print("     先に backend\\scripts\\load_excel.py を実行してください")
        return 1

    開始 = time.perf_counter()

    conn = get_connection(config.DB_PATH)
    try:
        print("検算しています")
        総売上 = report_service.検算する(conn)
        print(f"  検算OK 総売上 {総売上:,}円")

        print("レポートを組み立てています")
        中身 = report_service.build_report(conn)
    except report_service.レポート生成中止 as エラー:
        print(f"\n[NG] {エラー}")
        return 1
    finally:
        conn.close()

    report_service.save_cache(中身)

    所要 = time.perf_counter() - 開始

    print()
    print(f"完了: {config.REPORT_CACHE_PATH}")
    print(f"      {len(中身) / 1024:.0f} KB / 所要 {所要:.1f} 秒")

    if 引数.out:
        追加の出力先 = Path(引数.out)
        追加の出力先.parent.mkdir(parents=True, exist_ok=True)
        追加の出力先.write_bytes(中身)
        print(f"      {追加の出力先} にも書き出しました")

    return 0


if __name__ == "__main__":
    sys.exit(main())
