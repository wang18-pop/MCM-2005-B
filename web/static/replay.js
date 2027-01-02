const colors = ["#D97706", "#2563EB", "#7C3AED", "#059669"];
const limits = [60, 40];

// The engine assigns IDs in arrival order. Never discard pre-warmup arrivals.
export function stages(events, t) {
  const groups = [[], [], [], []];
  for (const e of events) {
    if (e.arrival_s > t) break;
    if (t >= e.exit_s) continue;
    const index = t < e.start_s ? 0 : t < e.paid_s ? 1 : t < e.merge_s ? 2 : 3;
    groups[index].push(e);
  }
  groups[2].sort((a, b) => a.paid_s - b.paid_s || a.id - b.id);
  return groups;
}

function box(ctx, x, y, w, h, r, color) {
  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, r);
  ctx.fill();
}

function label(ctx, text, x, y, color = "#334155", font = 12) {
  ctx.font = '600 ' + font + 'px "Microsoft YaHei","PingFang SC",sans-serif';
  ctx.fillStyle = color;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(text, x, y);
}

function car(ctx, x, y, width, color) {
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(width / 24, width / 24);
  box(ctx, -12, -5, 25, 13, 4, "#0f172a50");
  box(ctx, -12, -6.5, 24, 13, 4, "#fff");
  box(ctx, -11, -5.5, 22, 11, 3, color);
  box(ctx, -7, -4.5, 14, 9, 2, "#183454");
  box(ctx, -5, -4, 8, 8, 1.5, color);
  box(ctx, 9, -4, 2, 3, 1, "#fff5bd");
  box(ctx, 9, 1, 2, 3, 1, "#fff5bd");
  ctx.restore();
}

function ease(progress) {
  const f = Math.max(0, Math.min(1, progress));
  return f * f * (3 - 2 * f);
}

function road(ctx, w, h, count, groups, t) {
  const compact = w < 540;
  const mid = h / 2 + 9, gate = .46 * w, out = .78 * w;
  const lane = Math.min(34, h * .116);
  const pitch = Math.min((h - 54) / count, lane * 1.32);
  const plaza = Math.max(lane * 2, pitch * count / 2);
  const yAt = i => mid + (i - (count + 1) / 2) * pitch;
  const scale = Math.min(1, w / 700);
  const size = Math.min(29, pitch * 1.34, 32 * scale);
  const [waiting, paying, merging, leaving] = groups;

  ctx.fillStyle = "#f0f5fa";
  ctx.fillRect(0, 0, w, h);
  ctx.fillStyle = "#dae4ee";
  for (let x = 9; x < w; x += 15) {
    for (let y = 8; y < h; y += 15) ctx.fillRect(x, y, 1.5, 1.5);
  }
  const labels = compact ? ["入口 FCFS", "收费窗", "合流", "放行", "出口"]
    : ["4 车道入口", "共用队列 FCFS", "收费窗口", "合流排队", "等效放行", "4 车道出口"];
  const positions = compact ? [.18,.46,.625,.78,.92] : [.08,.265,.46,.625,.78,.924];
  labels.forEach((s, i) => label(ctx, s, positions[i] * w, 17));

  // One shared approach, fanning out only at the toll islands. The single
  // throat represents the exit headway, followed by four departure lanes.
  function path(f, reverse = false) {
    const a = mid + f * 2 * lane, b = mid + f * plaza, c = mid + f * lane * .69;
    if (!reverse) {
      ctx.moveTo(0,a);
      ctx.lineTo(.23*w,a);
      ctx.bezierCurveTo(.32*w,a,.32*w,b,.405*w,b);
      ctx.lineTo(.515*w,b);
      ctx.bezierCurveTo(.61*w,b,.64*w,c,.746*w,c);
      ctx.lineTo(.795*w,c);
      ctx.bezierCurveTo(.85*w,c,.85*w,a,.924*w,a);
      ctx.lineTo(w,a);
    } else {
      ctx.lineTo(w,a);
      ctx.lineTo(.924*w,a);
      ctx.bezierCurveTo(.85*w,a,.85*w,c,.795*w,c);
      ctx.lineTo(.746*w,c);
      ctx.bezierCurveTo(.64*w,c,.61*w,b,.515*w,b);
      ctx.lineTo(.405*w,b);
      ctx.bezierCurveTo(.32*w,b,.32*w,a,.23*w,a);
      ctx.lineTo(0,a);
    }
  }
  ctx.beginPath();
  path(-1);
  path(1,true);
  ctx.fillStyle = "#53667d";
  ctx.fill();
  for (const [thickness, color] of [[8,"#b4c5d6"],[5,"#fff"],[2,"#73879d"]]) {
    ctx.lineWidth = thickness;
    ctx.strokeStyle = color;
    ctx.stroke();
  }
  ctx.lineWidth = 1.3;
  ctx.strokeStyle = "#e1ebfa99";
  ctx.setLineDash([9,8]);
  for (const f of [-.5,0,.5]) {
    ctx.beginPath();
    ctx.moveTo(0,mid + f * 2 * lane);
    ctx.lineTo(.25*w,mid + f * 2 * lane);
    ctx.moveTo(.89*w,mid + f * 2 * lane);
    ctx.lineTo(w,mid + f * 2 * lane);
    ctx.stroke();
  }
  ctx.setLineDash([]);
  for (let i=0; i<4; i++) {
    const y = mid + (i-1.5)*lane;
    for (const x of [.047*w,.95*w]) {
      ctx.save();
      ctx.translate(x,y);
      ctx.scale(scale,scale);
      ctx.fillStyle = "#dce7f5b0";
      ctx.beginPath();
      ctx.moveTo(-10,-2); ctx.lineTo(2,-2); ctx.lineTo(2,-6);
      ctx.lineTo(11,0); ctx.lineTo(2,6); ctx.lineTo(2,2); ctx.lineTo(-10,2);
      ctx.fill();
      ctx.restore();
    }
  }
  const island = Math.min(w * .14, 103);
  for (let i=1; i<=count; i++) {
    const y = yAt(i), e = paying.find(item => item.booth === i);
    const x = gate - island / 2;
    ctx.strokeStyle = "#c7d7ed70";
    ctx.setLineDash([5,5]);
    ctx.beginPath();
    ctx.moveTo(.28*w,mid + (y-mid) * lane*1.7/plaza);
    ctx.lineTo(x,y);
    ctx.moveTo(x+island,y);
    ctx.quadraticCurveTo(.6*w,y,.746*w,mid);
    ctx.stroke();
    ctx.setLineDash([]);
    box(ctx,x,y-pitch*.42,island,pitch*.84,5,"#dbe6f3");
    box(ctx,x+2,y-pitch*.42+2,island-4,pitch*.84-4,4,"#f8fafc");
    label(ctx,i,x+island*.155,y,"#1e3a5f",compact ? 10 : 12);
    box(ctx,x+island*.88-3,y-3,6,6,3,e ? colors[1] : "#94a3b8");
    if (e) {
      const progress = (t-e.start_s)/(e.paid_s-e.start_s);
      // Only the first fraction of service moves into the assigned booth.
      const approach = ease(progress * 9);
      const target = gate + island*(progress-.5)*.18;
      car(ctx,target-(1-approach)*.14*w,mid+(y-mid)*approach,
          Math.min(size,island*.39),colors[1]);
    }
  }
  for (const side of [-1,1]) {
    box(ctx,out-11*scale,mid+side*lane*.63-3,22*scale,6,2,"#bef6e3");
  }
  function queue(list, at, span, rows, limit, color, name) {
    const cols = Math.ceil(Math.min(limit, list.length)/rows);
    const dx = Math.min(size+5, span / Math.max(cols,1));
    const n = Math.min(rows,list.length);
    for (let i=0; i<Math.min(list.length, limit); i++) {
      const e = list[i], entry = rows === 4;
      const x = at - (Math.floor(i/rows)+.5)*dx;
      const y = mid + (i%rows - (n-1)/2) * (entry ? lane : lane*.54);
      const age = entry ? t-e.arrival_s : t-e.paid_s;
      const f = ease(age / .6);
      const fromX = entry ? 0 : gate + island/2;
      const fromY = entry ? y : yAt(e.booth);
      car(ctx,fromX+(x-fromX)*f,fromY+(y-fromY)*f,
          Math.min(size,dx*.87,entry ? 30 : lane*.84),color);
    }
    if (list.length > limit) {
      const x = at-span, y = mid-2*lane-27;
      box(ctx,x,y,span,22,6,"#b91c1c");
      label(ctx,(compact ? "" : name+"积压 ")+list.length+" 辆",x+span/2,y+11,"white");
      box(ctx,x,mid+2*lane-4,span,7,3,"#dc2626");
      for (let j=0; j<10; j++) box(ctx,x+j*span/10,mid+2*lane-3,span/19,5,1,"#fca5a5");
    }
  }
  queue(waiting,.328*w,.305*w,4,limits[0],colors[0],"入口");
  queue(merging,.748*w,.195*w,2,limits[1],colors[2],"合流");
  for (const e of leaving) {
    const progress = (t-e.merge_s)/(e.exit_s-e.merge_s);
    const dy = ((e.id-1)%4-1.5)*lane*ease((progress-.24)/.5);
    car(ctx,out+progress*(w-out),mid+dy,size,colors[3]);
  }
}

export function createReplay(onChange) {
  const canvas = document.getElementById("road");
  const ctx = canvas.getContext("2d");
  const range = document.getElementById("timeline");
  const sample = document.getElementById("sample");
  const clock = document.getElementById("time");
  const counts = [1,2,3,4].map(i => document.getElementById("count"+i));
  const start = +range.min, end = +range.max;
  let trace, t = start, speed = 15, frame = 0, last;

  function draw() {
    const {width, height} = canvas.getBoundingClientRect();
    const ratio = window.devicePixelRatio || 1;
    if (canvas.width !== Math.round(width*ratio) || canvas.height !== Math.round(height*ratio)) {
      canvas.width = Math.round(width*ratio);
      canvas.height = Math.round(height*ratio);
    }
    ctx.setTransform(ratio,0,0,ratio,0,0);
    ctx.clearRect(0,0,width,height);
    range.value = t;
    clock.value = t.toFixed(1)+" s";
    if (!trace) {
      label(ctx,"等待回放数据",width/2,height/2);
      counts.forEach(c => c.textContent = "—");
      sample.hidden = true;
      return;
    }
    const groups = stages(trace.events,t);
    road(ctx,width,height,trace.params.booths,groups,t);
    counts.forEach((c,i) => c.textContent = groups[i].length);
    const notices = [];
    for (const [index, name, max] of [[0,"入口",limits[0]],[2,"合流",limits[1]]]) {
      const total = groups[index].length;
      if (total > max) notices.push(name+"队列已抽样展示（画布显示 "+max+" / 实际 "+total+" 辆，汇总统计使用全量数据）");
    }
    sample.hidden = !notices.length;
    sample.textContent = notices.join("；");
  }

  function pause() {
    cancelAnimationFrame(frame);
    frame = 0;
    onChange(false);
  }
  function tick(now) {
    t = Math.min(end,t+(now-last)*speed/1000);
    last = now;
    draw();
    if (t >= end) pause();
    else frame = requestAnimationFrame(tick);
  }
  function play() {
    if (!trace || frame) return;
    if (t >= end) t = start;
    last = performance.now();
    frame = requestAnimationFrame(tick);
    onChange(true);
  }
  range.oninput = () => { pause(); t = +range.value; draw(); };
  document.addEventListener("visibilitychange", () => { if (document.hidden) pause(); });
  new ResizeObserver(draw).observe(canvas);
  return {
    setSpeed(value) { speed = value; },
    load(data, autoplay) {
      pause();
      trace = data;
      range.disabled = !trace;
      t = start;
      draw();
      if (autoplay) play();
    },
    toggle() { if (frame) pause(); else play(); },
    restart() { pause(); t = start; draw(); play(); },
  };
}
