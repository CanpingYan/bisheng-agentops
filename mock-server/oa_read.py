"""Simulate a recipient acknowledging an already distributed report."""

import argparse
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from returns_api import ROLES, RUNTIME, SOURCE


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--snapshot", choices=("early", "reconciled"), default="reconciled"
    )
    parser.add_argument(
        "--role",
        choices=ROLES,
        action="append",
        required=True,
        help="可重复传入以模拟两个收件人分别阅知",
    )
    parser.add_argument("--origin", default="http://127.0.0.1:18781")
    parser.add_argument("--data-dir", type=Path, default=RUNTIME)
    opts = parser.parse_args()
    controls_file = opts.data_dir / "oa-readers.json"
    if not controls_file.exists():
        parser.error("请先启动模拟服务，并使用相同的 --data-dir")
    readers = json.loads(controls_file.read_text(encoding="utf-8"))

    for role in opts.role:
        body = {
            "region": SOURCE["region"],
            "base_week": SOURCE["baseline_week"],
            "current_week": SOURCE["current_week"],
            "snapshot": opts.snapshot,
            "role": role,
        }
        request = Request(
            opts.origin.rstrip("/") + "/oa/read",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={
                "Authorization": "Bearer " + readers[role],
                "Content-Type": "application/json",
            },
        )
        try:
            with urlopen(request, timeout=5) as response:
                report = json.load(response)
        except HTTPError as error:
            parser.exit(
                1, f"无法记录阅知（HTTP {error.code}），请先通过工作流分送报告。\n"
            )
        print(
            f"{role}已阅，{report['read_count']}/{report['recipient_count']} 人已阅。"
        )


if __name__ == "__main__":
    main()
