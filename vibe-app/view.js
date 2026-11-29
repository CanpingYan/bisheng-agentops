const base = document.documentElement.dataset.basePath;
const refreshButton = document.querySelector("#refresh");
const errorMessage = document.querySelector("#error");
const status = document.querySelector("#connection");

function draw(item) {
  const el = document.querySelector("#card").content.cloneNode(true);
  const node = (key) => el.querySelector(`[data-key="${key}"]`);
  const report = item.report;
  el.querySelector("h2").textContent = item.snapshot === "early" ? "阶段报告" : "正式分析报告";
  el.querySelector("article").dataset.created = String(report?.all_read ?? false);
  node("asof").textContent = item.as_of;
  node("notice").textContent = report?.notice_id ?? "待分送";
  const state = el.querySelector(".status");
  state.textContent = report ? `${report.read_count} / ${report.recipient_count} 已阅` : "待成文";
  state.dataset.tone = report?.all_read ? "approved" : "pending";
  if (!report) { el.querySelector(".empty").hidden = false; return el; }
  el.querySelector(".filled").hidden = false;
  node("finding").textContent = report.summary.finding;
  node("caveat").textContent = report.summary.caveat;
  el.querySelector("a").href = base + "/download/" + encodeURIComponent(report.report_id) + ".docx";
  for (const person of report.recipients) {
    const row = document.createElement("p"); row.className = "recipient";
    for (const value of [person.role, person.status === "READ" ? "已阅" : "待阅"]) {
      const span = document.createElement("span"); span.textContent = value; row.append(span);
    }
    node("people").append(row);
  }
  return el;
}

async function refresh() {
  refreshButton.disabled = true;
  try {
    const response = await fetch(base + "/api/dashboard", {cache: "no-store"});
    if (!response.ok) throw Error("读取失败");
    const data = await response.json();
    document.querySelector("#cases").replaceChildren(...data.cases.map(draw));
    errorMessage.hidden = true;
    status.textContent = "已刷新 " + new Date().toLocaleTimeString("zh-CN", {hour12: false});
  } catch {
    errorMessage.hidden = false; errorMessage.textContent = "报告数据暂不可用，请稍后刷新";
    status.textContent = "连接异常";
  } finally { refreshButton.disabled = false; }
}
refreshButton.addEventListener("click", refresh);
refresh();
