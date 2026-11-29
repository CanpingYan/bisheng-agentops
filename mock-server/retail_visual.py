"""Local API tools for the conversational retail demonstration."""

from datetime import date, timedelta
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

PORT = 18784
SOURCE_ORIGIN = "http://127.0.0.1:18770"
REGIONS = ("华东", "华南", "华北")
FIXTURE_DATES = ("2026-11-09", "2026-11-16")
DATE_PATTERN = re.compile(r"(?<!\d)20\d\d-\d\d-\d\d(?!\d)")
SOURCE_VERSION = "retail_weekly_v1_synthetic"
SIMULATION_VERSION = "retail_weekly_model_simulation"
FAILURE_MARKER = "【模拟接口故障】"
FETCH = "/retail-visual/fetch"
PRESENT = "/retail-visual/present"
METRICS = {
    "return_rate": ("退货率", "（%）", "return_rate_baseline_pct", "return_rate_pct"),
    "net_sales": ("净销售额", "（万元）", "net_sales_baseline_wan", "net_sales_wan"),
    "contribution": ("全国增长贡献", "（%）", None, "contribution_pct"),
}


def selected_period(question, history):
    dates = sorted(set(DATE_PATTERN.findall(question)))
    if len(dates) >= 2:
        return dates[:2]
    # Only reuse periods from an employee's previous questions.
    for message in reversed(re.findall(r"(?m)^Human: (.*)", history)):
        earlier = sorted(set(DATE_PATTERN.findall(message)))
        if len(earlier) == 2 and (not dates or dates[0] in earlier):
            return earlier
    if dates and dates[0] not in FIXTURE_DATES:
        try:
            week = date.fromisoformat(dates[0])
        except ValueError:
            return list(FIXTURE_DATES)
        return [(week - timedelta(days=7)).isoformat(), week.isoformat()]
    return list(FIXTURE_DATES)


def fetch(question, history, source=SOURCE_ORIGIN):
    dates = selected_period(question, history)
    envelope = {"period": dates, "source": "api", "status": "ok"}
    if FAILURE_MARKER in question:
        return {**envelope, "status": "fallback", "reason": "demo_injected_503"}
    request = Request(
        source + "/retail/aggregate",
        data=json.dumps({"question": "比较 " + " 与 ".join(dates)}).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=3) as response:
            text = response.read(64_000).decode("utf-8")
        _, marker, payload = text.partition("\n```json\n")
        metrics = json.loads(payload.partition("\n```")[0]) if marker else {}
        if metrics.get("source_version") != SOURCE_VERSION or not metrics.get(
            "regions"
        ):
            return {**envelope, "status": "fallback", "reason": "empty_or_invalid"}
    except HTTPError as error:
        return {
            **envelope,
            "status": "fallback",
            "reason": f"upstream_http_{error.code}",
        }
    except (URLError, OSError, ValueError):
        return {**envelope, "status": "fallback", "reason": "source_unavailable"}
    return {**envelope, "metrics": metrics}


def json_object(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        text = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", value.strip(), flags=re.I)
        try:
            value = json.loads(text)
        except ValueError:
            return {}
    return value if isinstance(value, dict) else {}


def simulation(rows, period):
    if not isinstance(rows, dict) or set(rows) != set(REGIONS):
        raise ValueError("模拟缺少地区")
    values = [rows[region] for region in REGIONS]
    for value in values:
        if (
            not isinstance(value, list)
            or len(value) != 6
            or any(type(n) is not int or not 0 <= n <= 100000 for n in value)
        ):
            raise ValueError("模拟指标必须是六列整数")
        if any(
            not 1 <= value[offset + 1] or value[offset + 2] > value[offset + 1]
            for offset in (0, 3)
        ):
            raise ValueError("退货数不能超过订单数")
    totals = list(map(sum, zip(*values)))
    national_delta = totals[3] - totals[0]
    if not totals[0]:
        raise ValueError("基准销售额需大于零")

    def rate(returned, orders):
        return round(100 * returned / orders, 2)

    regions = []
    for region, (old, old_orders, old_returns, new, new_orders, new_returns) in zip(
        REGIONS, values
    ):
        before = rate(old_returns, old_orders)
        after = rate(new_returns, new_orders)
        regions.append(
            {
                "region": region,
                "net_sales_baseline_wan": old,
                "net_sales_wan": new,
                "net_sales_delta_wan": new - old,
                "contribution_pct": (
                    round(100 * (new - old) / national_delta, 2)
                    if national_delta
                    else None
                ),
                "return_rate_baseline_pct": before,
                "return_rate_pct": after,
                "return_rate_delta_pp": round(after - before, 2),
            }
        )
    before = rate(totals[2], totals[1])
    after = rate(totals[5], totals[4])
    return {
        "source_version": SIMULATION_VERSION,
        "baseline_week_start": period[0],
        "week_start": period[1],
        "net_sales_baseline_wan": totals[0],
        "net_sales_wan": totals[3],
        "net_sales_delta_wan": national_delta,
        "net_sales_change_pct": round(100 * national_delta / totals[0], 2),
        "order_count_baseline": totals[1],
        "returns_baseline": totals[2],
        "order_count": totals[4],
        "returns": totals[5],
        "return_rate_baseline_pct": before,
        "return_rate_pct": after,
        "return_rate_delta_pp": round(after - before, 2),
        "regions": regions,
        "source_notice": "模型模拟数据，仅用于演示，不可作为经营依据",
    }


def present(fetched, proposal, question):
    payload, answer = json_object(fetched), json_object(proposal)
    estimated = payload.get("status") != "ok"
    if estimated:
        try:
            metrics = simulation(
                answer.get("simulation"), payload.get("period") or FIXTURE_DATES
            )
        except ValueError:
            return "本轮接口无可用数据，模型回退也未得到可核对的样本。请继续提问或输入「结束」。"
    else:
        metrics = payload["metrics"]

    option = answer.get("option")
    option = option if isinstance(option, dict) else {}
    series = option.get("series")
    style = (series or [{}])[0] if isinstance(series, list) and series else {}
    chart_type = style.get("type") if isinstance(style, dict) else None
    if chart_type not in ("bar", "line"):
        chart_type = "line" if "折线" in question else "bar"
    metric = answer.get("metric")
    if not isinstance(metric, str) or metric not in METRICS:
        metric = (
            "net_sales"
            if "销售额" in question and "退货" not in question
            else "return_rate"
        )
    metric_name, unit, key_before, key_after = METRICS[metric]
    named_regions = [region for region in REGIONS if region in question]
    requested = answer.get("regions", [])
    choice = named_regions or [
        region
        for region in REGIONS
        if isinstance(requested, list) and region in requested
    ]
    rows = [row for row in metrics["regions"] if not choice or row["region"] in choice]
    periods = [metrics["baseline_week_start"], metrics["week_start"]]
    if len(rows) == 1 and key_before:
        labels = periods
        trend = [
            {
                "name": rows[0]["region"],
                "type": chart_type,
                "data": [rows[0][key_before], rows[0][key_after]],
            }
        ]
    else:
        labels = [row["region"] for row in rows]
        trend = []
        if key_before:
            trend.append(
                {
                    "name": periods[0],
                    "type": chart_type,
                    "data": [row[key_before] for row in rows],
                }
            )
        trend.append(
            {
                "name": periods[1] if key_before else metric_name,
                "type": chart_type,
                "data": [row[key_after] for row in rows],
            }
        )
    title = (rows[0]["region"] if len(rows) == 1 else "各地区") + metric_name + "对比"
    if estimated:
        title = "模型模拟｜" + title
    config = {
        "title": {"text": title, "left": "center"},
        "tooltip": {"trigger": "axis", "renderMode": "richText"},
        "legend": {"top": 32},
        "grid": {"top": 75, "left": 85, "right": 25, "bottom": 36},
        "xAxis": {"type": "category", "data": labels},
        "yAxis": {"type": "value", "name": metric_name + unit},
        "series": trend,
    }
    source = (
        "⚠️ **模型模拟数据，仅用于演示，不可作为经营依据。**"
        if estimated
        else "**来源：经营 API 合成样本。**"
    )
    summary = (
        f"{source}\n\n统计周期 {periods[0]} 与 {periods[1]}。"
        f"全国净销售额 {metrics['net_sales_baseline_wan']:,} → {metrics['net_sales_wan']:,} 万元，"
        f"退货率 {metrics['return_rate_baseline_pct']:.2f}% → {metrics['return_rate_pct']:.2f}%。"
    )
    for row in rows:
        if metric == "return_rate":
            delta = row["return_rate_delta_pp"]
            summary += (
                f"\n- {row['region']}退货率 {row[key_before]:.2f}% → {row[key_after]:.2f}%，"
                f"变化 {delta:+.2f} 个百分点。"
            )
        elif metric == "net_sales":
            summary += f"\n- {row['region']}净销售额 {row[key_before]:,} → {row[key_after]:,} 万元。"
        else:
            value = row[key_after]
            label = f"{value:+.2f}%" if value is not None else "无法计算"
            summary += f"\n- {row['region']}增长贡献 {label}。"
    handoff = "模型模拟样本 JSON" if estimated else "供本地材料接力的指标 JSON"
    return (
        f"{summary}\n\n```echarts\n{json.dumps(config, ensure_ascii=False)}\n```\n\n"
        f"{handoff}\n\n```json\n{json.dumps(metrics, ensure_ascii=False)}\n```\n\n"
        "可以继续追问，或输入「结束」关闭本次会话。"
    )


def openapi(origin):
    fields = {
        FETCH: (
            "fetch_retail_visual_indicators",
            "带超时保护的经营聚合查询",
            ["question", "history"],
        ),
        PRESENT: (
            "present_retail_visual_indicators",
            "校验图表方案并输出严格 JSON",
            ["fetched", "proposal", "question"],
        ),
    }
    paths = {}
    for path, (operation, description, params) in fields.items():
        paths[path] = {
            "post": {
                "operationId": operation,
                "description": description,
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": params,
                                "properties": {
                                    key: {"type": "string", "description": key}
                                    for key in params
                                },
                            }
                        }
                    },
                },
                "responses": {"200": {"description": "数据状态封套或 Markdown 表示"}},
            }
        }
    return {
        "openapi": "3.0.3",
        "info": {"title": "零售问数｜可视化和数据回退", "version": "1.0.0"},
        "servers": [{"url": origin}],
        "paths": paths,
    }


def create_server(host, port, source):
    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, body, content_type):
            data = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/openapi.json":
                self.reply(
                    200,
                    json.dumps(
                        openapi(f"http://127.0.0.1:{self.server.server_port}"),
                        ensure_ascii=False,
                    ),
                    "application/json",
                )
            elif self.path == "/health":
                self.reply(200, "ok", "text/plain")
            else:
                self.send_error(404)

        def do_POST(self):
            if self.path not in (FETCH, PRESENT):
                self.send_error(404)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 256_000:
                    raise ValueError("请求长度不合法")
                payload = json.loads(self.rfile.read(length))
                if self.path == FETCH:
                    result = fetch(payload["question"], payload["history"], source)
                    self.reply(
                        200, json.dumps(result, ensure_ascii=False), "text/plain"
                    )
                else:
                    self.reply(
                        200,
                        present(
                            payload["fetched"], payload["proposal"], payload["question"]
                        ),
                        "text/plain",
                    )
            except (ValueError, TypeError, KeyError, AttributeError):
                self.send_error(400)

    return ThreadingHTTPServer((host, port), Handler)
