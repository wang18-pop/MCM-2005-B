import { createReplay } from "./replay.js";
import { createCharts } from "./charts.js";

const $ = id => document.getElementById(id);
const icons = {
  road:"M8 3 3 21M16 3l5 18M12 3v3m0 4v4m0 4v3",
  bolt:"M14 2 4 14h7l-1 8 10-12h-7z",
  cars:"M4 16v3m16-3v3M3 16v-5l3-6h12l3 6v5zM4 10h16M6 13h2m8 0h2",
  check:"M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M8 12l3 3 5-6",
  alert:"M12 3 2 21h20zM12 9v5m0 3v.2",
  wind:"M3 8h9a3 3 0 1 0-3-3M3 12h16a2 2 0 1 0-2-2M4 16h10a3 3 0 1 1-3 3",
  sliders:"M3 6h3m4 0h11M3 12h11m4 0h3M3 18h4m4 0h10M6 4h4v4H6zM14 10h4v4h-4zM7 16h4v4H7z",
  reset:"M4 4v6h6M4 10a8.5 8.5 0 1 1 1 7",
  replay:"M10 2 6 6l4 4M6 6h8a7 7 0 1 1-7 10",
  play:"M6 4v16l13-8z",pause:"M6 5h3v14H6zM15 5h3v14h-3z",
  target:"M21 12a9 9 0 1 1-9-9M17 12a5 5 0 1 1-5-5M12 12l8-8m-3 0v3h3",
  video:"M3 5h13v14H3zM16 10l5-3v10l-5-3",
  clock:"M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 6v6l4 2",
  pulse:"M2 12h5l3-9 4 18 3-9h5",
  layers:"m2 8 10-5 10 5-10 5zM2 12l10 5 10-5M2 16l10 5 10-5",
  chart:"M3 3v18h18M8 16v-6m5 6V5m5 11v-3",
};
function icon(node, name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg","svg");
  svg.setAttribute("viewBox","0 0 24 24");
  svg.setAttribute("width","18");
  svg.setAttribute("height","18");
  svg.setAttribute("aria-hidden","true");
  const path = document.createElementNS(svg.namespaceURI,"path");
  for (const [k,v] of Object.entries({d:icons[name],stroke:"currentColor","stroke-width":1.9,
    fill:["play","pause"].includes(name) ? "currentColor" : "none",
    "stroke-linejoin":"round","stroke-linecap":"round"})) path.setAttribute(k,v);
  svg.append(path);
  node.prepend(svg);
}
document.querySelectorAll("[data-icon]").forEach(node => icon(node,node.dataset.icon));

const replay = createReplay(playing => {
  $("toggle").textContent = playing ? "暂停" : "运行";
  icon($("toggle"),playing ? "pause" : "play");
});
const charts = createCharts(booths => change({booths}));
const shortcuts = document.querySelectorAll("[data-scene]");
const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
let config, params, request, speed = 15;

async function getData(url, options) {
  const response = await fetch(url, options);
  let data;
  try {
    data = await response.json();
  } catch {
    throw new Error("服务响应格式异常（HTTP " + response.status + "）");
  }
  if (!response.ok) throw new Error(data.error || "请求失败（HTTP " + response.status + "）");
  return data;
}

function controls() {
  const {booths, arrival_rate_vph:rate, alpha} = params;
  $("booths").value = booths;
  $("boothValue").value = booths;
  $("minus").disabled = booths <= +$("booths").min;
  $("plus").disabled = booths >= +$("booths").max;
  for (const button of shortcuts) {
    button.setAttribute("aria-pressed",button.dataset.scene === [rate,booths,alpha].join(","));
  }
  for (const key of ["alpha","arrival_rate_vph","speed"]) {
    for (const button of $(key).children) {
      button.setAttribute("aria-pressed",+button.value === (key === "speed" ? speed : params[key]));
    }
  }
}

function metrics(id, values) {
  const list = $(id).querySelector("dl");
  list.replaceChildren();
  for (const [name,key,unit,digits] of [
    ["平均总时间","avg_total_time_s","s",3],
    ["入口等待","avg_wait_s","s",3],
    ["合流等待","avg_merge_delay_s","s",3],
    ["吞吐量","throughput_vph","辆/小时",id === "single" ? 0 : 2],
    ["期末积压","backlog","辆",id === "single" ? 0 : 2],
  ]) {
    const group = document.createElement("div");
    const dt = document.createElement("dt"), dd = document.createElement("dd");
    dt.textContent = name;
    dd.textContent = values ? values[key].toFixed(digits) : "—";
    const suffix = document.createElement("small");
    suffix.textContent = unit;
    dd.append(suffix);
    group.append(dt,dd);
    list.append(group);
  }
}

function showResults(data, trace) {
  const b = params.booths;
  const row = data.rows.find(r => r.booths === b);
  const best = data.best.best_booths;
  const overloaded = data.best.status === "overloaded";
  const [name,style] = overloaded ? ["所有候选均过载","bad"] :
    !row.feasible ? ["当前窗口过载，另有可行方案","warn"] :
    b === best ? ["可行且推荐","good"] : ["可行（非最优）","info"];
  $("badge").hidden = false;
  $("badge").textContent = name;
  $("badge").className = style;
  $("best").textContent = overloaded ? "过载/无可行解" : best+" 窗";
  $("best").classList.toggle("bad-text",overloaded);
  $("capacity").textContent = +row.bottleneck_capacity_vph.toFixed(1);
  const rate = document.createElement("span");
  rate.textContent = " / "+params.arrival_rate_vph;
  $("capacity").append(rate);
  $("reason").hidden = !!row.feasible;
  $("reason").textContent = "当前 "+b+" 窗"+row.overload_reason+"（收费 "+row.toll_capacity_vph+
    "，合流 "+(+row.exit_capacity_vph.toFixed(1))+" 辆/小时）。";
  $("comparison").textContent = data.comparison_vs_baseline.conclusion;
  $("singleNote").textContent = b+" 窗 · 观察期统计";
  $("sd").textContent = "总时间标准差 "+row.sd_total_s.toFixed(3)+" s";
  $("context").textContent = "λ = "+params.arrival_rate_vph+" 辆/小时 · α = "+params.alpha+" · "+config.repeats+" 次实验平均";
  metrics("single",trace.metrics);
  metrics("average",row);
  charts(data,b);
}

function clearResults(message, loading = false) {
  for (const id of ["badge","reason"]) $(id).hidden = true;
  for (const id of ["best","capacity"]) $(id).textContent = "—";
  for (const id of ["singleNote","sd","context"]) $(id).textContent = "";
  $("comparison").textContent = message;
  metrics("single");
  metrics("average");
  if (!loading) charts(null);
  replay.load(null);
}

function failure(error) {
  const msg = error.message || "无法加载，请检查本地服务后刷新";
  $("message").textContent = msg;
  $("message").hidden = false;
  clearResults(msg);
}

async function change(partial, autoplay = true) {
  params = {...params,...partial};
  controls();
  request?.abort();
  request = new AbortController();
  const {signal} = request;
  $("toggle").disabled = $("restart").disabled = true;
  $("message").hidden = true;
  for (const id of ["plots","details"]) $(id).setAttribute("aria-busy",true);
  clearResults("正在读取实验数据…",true);
  const query = new URLSearchParams({alpha:params.alpha,arrival_rate_vph:params.arrival_rate_vph});
  try {
    const [summary,trace] = await Promise.all([
      getData("/api/summary?"+query,{signal}),
      getData("/api/simulate",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify(params),signal}),
    ]);
    if (signal.aborted) return;
    showResults(summary,trace);
    replay.load(trace,autoplay && !reduced.matches);
    $("toggle").disabled = $("restart").disabled = false;
  } catch (error) {
    if (!signal.aborted) failure(error);
  } finally {
    if (!signal.aborted) {
      for (const id of ["plots","details"]) $(id).setAttribute("aria-busy",false);
    }
  }
}

function setSpeed(value) {
  speed = value;
  replay.setSpeed(speed);
  controls();
}

async function init() {
  config = await getData("/api/config");
  for (const [key,choices] of Object.entries({
    arrival_rate_vph:config.rate_grid, alpha:config.alpha_grid, speed:[1,5,15,30,60],
  })) {
    for (const value of choices) {
      const button = document.createElement("button");
      button.value = value;
      button.textContent = value+(key === "speed" ? "×" : "");
      button.onclick = () => key === "speed" ? setSpeed(value) : change({[key]:value});
      $(key).append(button);
    }
  }
  for (const button of shortcuts) {
    const [arrival_rate_vph,booths,alpha] = button.dataset.scene.split(",").map(Number);
    button.onclick = () => change({arrival_rate_vph,booths,alpha});
  }
  $("booths").oninput = e => change({booths:+e.target.value});
  $("minus").onclick = () => change({booths:params.booths-1});
  $("plus").onclick = () => change({booths:params.booths+1});
  $("toggle").onclick = replay.toggle;
  $("restart").onclick = replay.restart;
  $("reset").onclick = () => {setSpeed(15); change(config.defaults,false);};
  await change(config.defaults,false);
}
init().catch(failure);
