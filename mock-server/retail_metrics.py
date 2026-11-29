def main(question: str) -> dict:
    import json

    baseline_week = "2026-11-09"
    current_week = "2026-11-16"
    if baseline_week not in question or current_week not in question:
        return {
            "summary": "这个试验只包含两周聚合数据。请输入 2026-11-16 与 2026-11-09 两个周一日期。",
            "metrics_json": "{}",
        }

    # 每行依次为地区、上周净销售额（万元）/订单数/退货订单数、本周同口径数据。
    source_rows = [
        ("华东", 420, 840, 42, 455, 910, 36),
        ("华南", 300, 600, 36, 330, 660, 66),
        ("华北", 280, 560, 28, 265, 530, 32),
    ]
    baseline_sales, baseline_orders, baseline_returns, sales, orders, returns = (
        sum(row[index] for row in source_rows) for index in range(1, 7)
    )
    national_delta = sales - baseline_sales
    baseline_return_rate = baseline_returns / baseline_orders * 100
    return_rate = returns / orders * 100

    regions = []
    for (
        region,
        last_sales,
        last_orders,
        last_returns,
        next_sales,
        next_orders,
        next_returns,
    ) in source_rows:
        delta = next_sales - last_sales
        previous_rate = last_returns / last_orders * 100
        current_rate = next_returns / next_orders * 100
        regions.append(
            {
                "region": region,
                "net_sales_baseline_wan": last_sales,
                "net_sales_wan": next_sales,
                "net_sales_delta_wan": delta,
                "contribution_pct": round(delta / national_delta * 100, 2),
                "return_rate_baseline_pct": round(previous_rate, 2),
                "return_rate_pct": round(current_rate, 2),
                "return_rate_delta_pp": round(current_rate - previous_rate, 2),
            }
        )

    metrics = {
        "source_version": "retail_weekly_v1_synthetic",
        "baseline_week_start": baseline_week,
        "week_start": current_week,
        "net_sales_baseline_wan": baseline_sales,
        "net_sales_wan": sales,
        "net_sales_delta_wan": national_delta,
        "net_sales_change_pct": round(national_delta / baseline_sales * 100, 2),
        "returns_baseline": baseline_returns,
        "order_count_baseline": baseline_orders,
        "returns": returns,
        "order_count": orders,
        "return_rate_baseline_pct": round(baseline_return_rate, 2),
        "return_rate_pct": round(return_rate, 2),
        "return_rate_delta_pp": round(return_rate - baseline_return_rate, 2),
        "regions": regions,
    }
    table_rows = [
        f"| {row['region']} | {row['net_sales_delta_wan']:+d} | {row['contribution_pct']:+.0f}% | "
        f"{row['return_rate_baseline_pct']:.2f}% → {row['return_rate_pct']:.2f}% |"
        for row in regions
    ]
    summary = "\n".join(
        [
            f"数据源版本 `{metrics['source_version']}`，合成数据，口径为周一至周日。",
            f"比较 {baseline_week} 与 {current_week} 当周数据，金额单位为万元。",
            "",
            f"- 全国净销售额 {baseline_sales} → {sales}，增加 {national_delta} 万元，环比 "
            f"{metrics['net_sales_change_pct']:+.2f}%。",
            f"- 全国退货率 {baseline_return_rate:.2f}% → {return_rate:.2f}%，"
            f"增加 {metrics['return_rate_delta_pp']:.2f} 个百分点。",
            "",
            "| 地区 | 净销售增量（万元） | 全国增长贡献 | 退货率（上周 → 本周） |",
            "| --- | ---: | ---: | ---: |",
            *table_rows,
            "",
            "退货率按退货订单数 ÷ 总订单数计算，全国率用全国计数计算。",
            "增长贡献按地区净销售额增量 ÷ 全国净销售额增量计算。",
        ]
    )
    return {"summary": summary, "metrics_json": json.dumps(metrics, ensure_ascii=False)}
