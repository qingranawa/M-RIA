"use strict";
(() => {
  const el = id => document.getElementById(id);
  const data = JSON.parse(el("workbench-data").textContent);
  const fixture = el("fixture");
  const left = el("left-arm");
  const right = el("right-arm");
  const download = el("export-selection");
  const arms = ["A", "B", "C", "D"];
  const svgNS = "http://www.w3.org/2000/svg";
  let report;

  const node = (tag, text) => {
    const item = document.createElement(tag);
    if (text !== undefined) item.textContent = text;
    return item;
  };
  const svgNode = (tag, attributes, text) => {
    const item = document.createElementNS(svgNS, tag);
    for (const [key, value] of Object.entries(attributes)) item.setAttribute(key, String(value));
    if (text !== undefined) item.textContent = text;
    return item;
  };
  const rational = value => {
    const [n, d = "1"] = value.split("/");
    return [BigInt(n), BigInt(d)];
  };
  const subtract = ([an, ad], [bn, bd]) => {
    const numerator = an * bd - bn * ad;
    const denominator = ad * bd;
    let a = numerator < 0n ? -numerator : numerator;
    let b = denominator;
    while (b !== 0n) [a, b] = [b, a % b];
    return denominator === a ? String(numerator / a) : `${numerator / a}/${denominator / a}`;
  };

  const compare = () => {
    const rows = report.result.output.results;
    const [la, ha] = rows[left.value].bounds.map(rational);
    const [lb, hb] = rows[right.value].bounds.map(rational);
    const low = subtract(la, lb);
    const high = subtract(ha, hb);
    const enclosure = [subtract(la, hb), subtract(ha, lb)];
    const baseline = data.comparisons.find(row => row.left === left.value && row.right === right.value);
    if (!baseline || baseline.lower_endpoint_delta !== low || baseline.upper_endpoint_delta !== high ||
        JSON.stringify(baseline.possible_interval_enclosure) !== JSON.stringify(enclosure)) {
      throw new Error("合成差分与 SDK 快照不匹配");
    }
    el("lower-delta").textContent = low;
    el("upper-delta").textContent = high;
    el("enclosure").textContent = `[${enclosure.join(", ")}]`;
    return baseline;
  };
  const position = bound => {
    const [n, d] = rational(bound);
    return 46 + 4.66 * Number(n) / Number(d);
  };
  const showReplay = output => {
    const tbody = el("range-rows");
    tbody.replaceChildren();
    const chart = svgNode("svg", {viewBox: "0 0 560 147", "aria-hidden": "true"});
    for (const [i, arm] of arms.entries()) {
      const row = output.results[arm];
      const tr = node("tr");
      const th = node("th", arm);
      th.scope = "row";
      tr.append(th, ...[...row.bounds, row.G1, row.rule].map(value => node("td", value)));
      tbody.append(tr);
      const y = 16 + 32 * i;
      chart.append(svgNode("text", {x: 16, y: y + 4}, arm),
                   svgNode("line", {x1: 46, x2: 512, y1: y, y2: y, class: "rail"}),
                   svgNode("line", {x1: position(row.bounds[0]), x2: position(row.bounds[1]),
                                    y1: y, y2: y, class: "interval"}));
    }
    chart.append(svgNode("text", {x: 46, y: 142}, "0"), svgNode("text", {x: 493, y: 142}, "100"));
    el("range-chart").replaceChildren(chart);
    compare();
  };
  const showRehearsal = output => {
    el("receipt-progress").textContent = `${output.accepted_events} / ${output.expected_submissions} 个收件，拒绝 ${output.rejected_events}。真实案例和评审员均为 0。`;
    const meter = el("receipt-meter");
    meter.max = output.expected_submissions;
    meter.value = output.accepted_events;
    const views = el("views");
    views.replaceChildren();
    for (const [key, label] of [["model_first", "模型视图 · 第一次"], ["model_next", "模型视图 · 第二次"], ["reference", "独立参照视图"]]) {
      const value = output.role_views[key];
      const section = node("details");
      section.append(node("summary", label), node("p", `阶段：${value.phase}；${value.evidence}`));
      views.append(section);
    }
  };
  const showEvidence = output => {
    const evidence = el("evidence");
    evidence.replaceChildren();
    const fields = [
      ["夹具", report.fixture],
      ["契约版本", report.result.contract_version],
      ["模型钉扎", report.result.model.model_id + " " + report.result.model.model_version],
      ["契约响应 SHA-256", report.result_sha256],
    ];
    if (report.fixture === "rp004-replay") fields.push(
      ["归档 SHA-256", output.archive_sha256], ["重放 SHA-256", output.run_sha256],
    );
    else fields.push(["构造收件摘要", output.receipt_sha256]);
    for (const [label, value] of fields) {
      const dd = node("dd");
      dd.append(node("code", value));
      evidence.append(node("dt", label), dd);
    }
  };
  const select = () => {
    report = data.reports.find(item => item.fixture === fixture.value);
    if (!report) throw new Error("未找到固定示例");
    const output = report.result.output;
    const replay = report.fixture === "rp004-replay";
    if (replay) showReplay(output); else showRehearsal(output);
    el("replay").hidden = el("compare").hidden = !replay;
    el("rehearsal").hidden = replay;
    el("active-caption").textContent = report.title;
    el("export-state").textContent = "";
    showEvidence(output);
  };
  for (const item of data.reports) {
    const option = node("option", item.title);
    option.value = item.fixture;
    fixture.append(option);
  }
  fixture.addEventListener("change", select);
  for (const field of [left, right]) field.addEventListener("change", compare);
  download.addEventListener("click", () => {
    const selection = {
      format: "M-RIA-ENG-SYNTHETIC-SELECTION/1",
      status: data.status,
      data_classification: data.data_classification,
      authorized_for_real_use: false,
      report,
      comparison: report.fixture === "rp004-replay" ? compare() : null,
    };
    const url = URL.createObjectURL(new Blob([JSON.stringify(selection, null, 2) + "\n"], {type: "application/json"}));
    const link = node("a");
    link.href = url;
    link.download = report.fixture + "-selection.json";
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    el("export-state").textContent = "已发起下载。当前结果是本地摘录，不是签名工件。";
  });
  select();
  fixture.disabled = download.disabled = false;
})();
