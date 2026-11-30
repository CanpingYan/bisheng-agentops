const basePath = document.body.dataset.basePath;
const detail = document.querySelector("#detail");
const itemsList = document.querySelector("#items");
const status = document.querySelector("#status");
const filters = document.querySelectorAll("[data-filter]");
const refresh = document.querySelector("#refresh");
const kinds = { report: "报告单", approval: "审批单" };
let entries = [];
let selectedFilter = "all";
let selectedId;

function element(tag, className, content) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (content) node.textContent = content;
  return node;
}

function kindLabel(entry) {
  return element("span", `item-kind ${entry.kind}`, kinds[entry.kind]);
}

function renderDetail(entry) {
  if (!entry) {
    detail.replaceChildren(element("p", "detail-note", "暂无可查看的事项。"));
    return;
  }

  const header = element("div", "detail-header");
  header.append(kindLabel(entry), element("span", "reference", entry.id));
  const heading = element("h2", "", entry.title);
  heading.id = "detail-title";
  detail.replaceChildren(
    header,
    heading,
    element("div", "item-meta", `${entry.sender}　·　${entry.sent_at}`),
    element("p", "detail-summary", entry.summary),
  );

  if (entry.metrics.length) {
    const metrics = element("dl", "metrics");
    for (const { label, value, note } of entry.metrics) {
      const metric = element("div", "metric");
      const description = element("dd");
      description.append(element("span", "metric-value", value), element("span", "metric-note", note));
      metric.append(element("dt", "", label), description);
      metrics.append(metric);
    }
    detail.append(metrics);
  }

  for (const section of entry.sections) {
    const content = element("section", "detail-section");
    const points = element("ul");
    for (const point of section.items) points.append(element("li", "", point));
    content.append(element("h3", "", section.title), points);
    detail.append(content);
  }
}

function renderEntries() {
  const visible = entries.filter((entry) => selectedFilter === "all" || entry.kind === selectedFilter);
  const selected = visible.find((entry) => entry.id === selectedId)
    ?? visible.find((entry) => entry.kind === "report")
    ?? visible[0];
  selectedId = selected?.id;
  document.querySelector("#total").textContent = String(entries.length);
  status.hidden = visible.length > 0;
  status.textContent = visible.length ? "" : "暂无待阅事项。";

  itemsList.replaceChildren();
  for (const entry of visible) {
    const row = element("li");
    const button = element("button", "item");
    button.type = "button";
    button.setAttribute("aria-controls", "detail");
    button.setAttribute("aria-pressed", String(entry.id === selectedId));
    button.append(
      kindLabel(entry),
      element("strong", "item-title", entry.title),
      element("span", "item-meta", `${entry.sender}　·　${entry.sent_at}`),
    );
    button.addEventListener("click", () => {
      selectedId = entry.id;
      for (const other of itemsList.querySelectorAll("button")) {
        other.setAttribute("aria-pressed", String(other === button));
      }
      renderDetail(entry);
      if (matchMedia("(max-width: 750px)").matches) detail.focus();
    });
    row.append(button);
    itemsList.append(row);
  }
  renderDetail(selected);
}

for (const button of filters) {
  button.addEventListener("click", () => {
    selectedFilter = button.dataset.filter;
    for (const filter of filters) filter.setAttribute("aria-pressed", String(filter === button));
    renderEntries();
  });
}

async function load() {
  refresh.disabled = true;
  for (const button of filters) button.disabled = true;
  status.textContent = "正在获取待阅事项…";
  status.hidden = false;
  try {
    const response = await fetch(`${basePath}/api/reviews`, { headers: { Accept: "application/json" } });
    const data = await response.json();
    if (!response.ok) {
      status.textContent = data.message || "加载失败，请重试。";
      entries = [];
      itemsList.replaceChildren();
      renderDetail(null);
      document.querySelector("#total").textContent = "";
      return;
    }
    document.querySelector("#viewer").textContent = data.demo
      ? "本地预览 · 华南区域经理的模拟待阅事项"
      : `${data.viewer} · 查看分送给你的审批单与报告单`;
    entries = data.items;
    renderEntries();
    for (const button of filters) button.disabled = false;
  } catch {
    status.textContent = "加载失败，请刷新重试。";
    entries = [];
    itemsList.replaceChildren();
    renderDetail(null);
    document.querySelector("#total").textContent = "";
  } finally {
    refresh.disabled = false;
  }
}

refresh.addEventListener("click", load);
load();
