"""A loopback-only HTTP fixture for the OA inbox."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit


RETURN_REPORT = {
    "id": "RPT-HN-20261116-F",
    "kind": "report",
    "title": "华南退货率上升原因分析报告",
    "sender": "零售经营分析",
    "sent_at": "2026-11-23 17:00",
    "summary": "核对版已分送管理岗位。商品功能类退货贡献了本次涨幅的四分之三。",
    "metrics": [
        {"label": "基线周退货率", "value": "6.00%", "note": "36 笔 / 600 单"},
        {"label": "本周退货率", "value": "10.00%", "note": "66 笔 / 660 单"},
        {"label": "退货率变化", "value": "+4.00", "note": "个百分点"},
    ],
    "sections": [
        {
            "title": "退货率涨幅分解",
            "items": [
                "商品功能 +3.00 个百分点，占总涨幅 75%",
                "未编码 +0.82、物流破损 +0.32、色差 −0.14 个百分点",
            ],
        },
        {
            "title": "后续核查",
            "items": [
                "SL-428、批次 HN261116-B2 的主仓拉链异常来自同批工单和门店复测，是样本线索。",
                "整批缺陷率和制造原因仍待确认。跟进批次核查，并补录本周剩余 12 笔未编码退货。",
            ],
        },
    ],
}

FOLLOWUP_APPROVAL = {
    "id": "OA-RET-HN-2026-058",
    "kind": "approval",
    "title": "华南退货异常专项排查｜批次核查方案",
    "sender": "华南售后运营",
    "sent_at": "2026-11-24 09:30",
    "summary": "请管理者查看 SL-428 同批次商品的临时处置和复测安排。",
    "metrics": [],
    "sections": [
        {
            "title": "提请查看的措施",
            "items": [
                "暂缓 HN261116-B2 批次出库，保留订单、工单和现货记录。",
                "由仓库和两家门店合计抽检 30 件，记录主仓拉链复测结果。",
                "由售后团队连续跟踪 7 天，汇总新增退货与同批次问题。",
            ],
        },
    ],
}

PENDING_BY_VIEWER = {
    ("1", "1"): (FOLLOWUP_APPROVAL, RETURN_REPORT),
    ("1", "oa-after-sales-demo"): (RETURN_REPORT,),
}


class MockOAHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        if url.path != "/oa/v1/reviews/pending":
            self.send_error(404)
            return

        query = parse_qs(url.query)
        viewer = (query.get("tenant_id", [""])[0], query.get("assignee_id", [""])[0])
        data = json.dumps({"items": PENDING_BY_VIEWER.get(viewer, ())}, ensure_ascii=False)
        body = data.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


def start_mock_oa():
    return ThreadingHTTPServer(("127.0.0.1", 0), MockOAHandler)
