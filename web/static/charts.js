// Only the server's selected record marks a recommendation, including ties.
const fmt = n => n.toFixed(3);
const ns = "http://www.w3.org/2000/svg";
function element(parent, tag, attrs, text) {
  const node = document.createElementNS(ns,tag);
  for (const [key,val] of Object.entries(attrs)) node.setAttribute(key,val);
  if (text !== undefined) node.textContent = text;
  parent.append(node);
  return node;
}

function plot(container, rows, best, current, select, split) {
  const width = container.clientWidth;
  if (width <= 60) return;
  const left = 39, base = 205, step = (width-left-7)/rows.length;
  const bar = Math.min(38,step*.62);
  container.replaceChildren();
  const svg = element(container,"svg",{viewBox:"0 0 "+width+" 245",role:"group",
    "aria-label":split ? "入口和合流等待堆叠图" : "平均总时间柱状图"});
  const tip = document.createElement("div");
  tip.className = "tip";
  tip.hidden = true;
  container.append(tip);
  if (!split) {
    const pattern = element(element(svg,"defs",{}),"pattern",
      {id:"hatch",width:7,height:7,patternUnits:"userSpaceOnUse",patternTransform:"rotate(40)"});
    element(pattern,"rect",{width:7,height:7,fill:"#fee2e2"});
    element(pattern,"rect",{width:2,height:7,fill:"#dc2626"});
  }
  const value = r => split ? r.avg_wait_s+r.avg_merge_delay_s : r.avg_total_time_s;
  const max = Math.max(...rows.map(value), 1e-6);
  const unit = 10 ** Math.floor(Math.log10(max/4));
  const tick = Math.ceil(max/4/unit)*unit;
  const ticks = split ? [0,1,2,3,4].map(i => i*tick) :
    [1,2,5,10,20,50,100,200,500,1000,2000,5000].filter(n => n<=max*1.1);
  const top = split ? 4*tick : Math.log10(max*1.12);
  const height = n => 181*(split ? n : Math.log10(n))/top;
  for (const n of ticks) {
    const y = base-height(n);
    element(svg,"line",{x1:left,x2:width-7,y1:y,y2:y,stroke:"#e2e8f0","stroke-dasharray":"4 3"});
    element(svg,"text",{x:left-6,y:y+4,"text-anchor":"end"},+n.toPrecision(3));
  }
  rows.forEach((row,i) => {
    const b = row.booths, x = left+(i+.5)*step;
    const status = b === best ? "推荐" : row.feasible ? "可行" : "过载";
    const desc = b+" 窗 · "+status+"\n"+(split ?
      "入口 "+fmt(row.avg_wait_s)+" s\n合流 "+fmt(row.avg_merge_delay_s)+" s" :
      "平均总时间 "+fmt(row.avg_total_time_s)+" s");
    const g = element(svg,"g",{role:"button",tabindex:0,"aria-label":desc,"aria-pressed":b===current});
    element(g,"rect",{class:"hit",x:x-step/2+1,y:8,width:step-2,height:224,rx:5,
      fill:b===current ? "#eff6ff" : "transparent"});
    const h = height(value(row));
    const rect = (y,h,fill) => element(g,"rect",{x:x-bar/2,y,width:bar,height:h,fill,rx:2});
    if (split) {
      rect(base-height(row.avg_wait_s),height(row.avg_wait_s),"#d97706");
      rect(base-h,height(row.avg_merge_delay_s),"#7c3aed");
    } else {
      rect(base-h,h,!row.feasible ? "url(#hatch)" : b === best ? "#059669" : "#4781ef");
    }
    if (step > 48) element(g,"text",{x,y:base-h-6,"text-anchor":"middle"},value(row).toFixed(1));
    element(g,"text",{x,y:224,"text-anchor":"middle",class:b===current ? "selected" : ""},b);
    g.onpointerenter = g.onfocus = () => {
      tip.textContent = desc;
      tip.hidden = false;
      tip.style.left = Math.max(0,Math.min(width-tip.offsetWidth,x-tip.offsetWidth/2))+"px";
    };
    g.onpointerleave = g.onblur = () => { tip.hidden = true; };
    g.onclick = () => select(b);
    g.onkeydown = event => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        select(b);
      }
    };
  });
  element(svg,"text",{x:width/2,y:243,"text-anchor":"middle"},"收费窗口数 B");
}

export function createCharts(select) {
  const totals = document.getElementById("totals"), delays = document.getElementById("delays");
  const table = document.getElementById("plans");
  let summary, current;
  function render() {
    if (!summary) return;
    const best = summary.best.best_booths;
    plot(totals,summary.rows,best,current,select,false);
    plot(delays,summary.rows,best,current,select,true);
  }
  new ResizeObserver(render).observe(totals);
  return function update(data, b) {
    summary = data;
    current = b;
    table.replaceChildren();
    if (!data) {
      totals.replaceChildren();
      delays.replaceChildren();
      return;
    }
    render();
    for (const r of data.rows) {
      const selected = r.booths === b;
      const recommended = r.booths === data.best.best_booths;
      const tr = table.insertRow();
      tr.classList.toggle("over", !r.feasible);
      tr.classList.toggle("current", selected);
      tr.classList.toggle("recommended", recommended);
      tr.onclick = () => select(r.booths);
      const first = tr.insertCell();
      const button = document.createElement("button");
      button.textContent = r.booths;
      button.setAttribute("aria-label","切换至 "+r.booths+" 窗");
      button.setAttribute("aria-pressed",selected);
      first.append(button);
      if (selected) first.append(" 当前");
      const cells = [fmt(r.avg_wait_s),fmt(r.avg_merge_delay_s),fmt(r.avg_total_time_s),
        fmt(r.sd_total_s),r.throughput_vph.toFixed(2),r.backlog.toFixed(2),r.bottleneck_capacity_vph.toFixed(1)];
      for (const text of cells) tr.insertCell().textContent = text;
      const flag = document.createElement("span");
      flag.className = "flag "+(recommended ? "good" : r.feasible ? "info" : "bad");
      flag.textContent = recommended ? "可行 · 推荐" : r.feasible ? "可行" : "过载";
      flag.title = r.overload_reason;
      tr.insertCell().append(flag);
    }
  };
}
