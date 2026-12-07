import { showClassroom } from "./classroom.js";

const byId = (id) => document.getElementById(id);
const put = (id, content) => { byId(id).textContent = content; };
const state = { current: null, exercise: null, pending: false };

async function api(path, data) {
  const options = data === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data),
  };
  const response = await fetch("/api" + path, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error);
  return result;
}

function status(message, error = false) {
  put("status", message);
  byId("status").classList.toggle("error", error);
}

async function run(action) {
  if (state.pending) return;
  state.pending = true;
  try {
    await action();
  } catch (error) {
    status(error.message, true);
  } finally {
    state.pending = false;
  }
}

function node(tag, text) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  return el;
}

function button(text, action) {
  const el = node("button", text);
  el.type = "button";
  el.addEventListener("click", action);
  return el;
}

function fill(id, values, label, value) {
  byId(id).replaceChildren(...values.map((item) => {
    const option = node("option", label(item));
    option.value = value(item);
    return option;
  }));
}

const LINKS = [
  ["left_shoulder", "right_shoulder"], ["left_shoulder", "left_elbow"],
  ["right_shoulder", "right_elbow"], ["left_elbow", "left_wrist"],
  ["right_elbow", "right_wrist"], ["left_shoulder", "hip"], ["right_shoulder", "hip"],
];

class Player {
  constructor(container, label) {
    this.canvas = node("canvas");
    this.canvas.width = 640;
    this.canvas.height = 360;
    this.canvas.setAttribute("aria-label", label);
    this.play = button("播放", () => this.toggle());
    this.slider = node("input");
    this.slider.type = "range";
    this.slider.min = 0;
    this.slider.setAttribute("aria-label", label + "帧");
    this.slider.addEventListener("input", () => {
      this.pause();
      this.window = [0, this.frames.length];
      this.seek(Number(this.slider.value));
    });
    this.readout = node("output");
    this.controls = node("div");
    this.controls.className = "controls";
    this.controls.append(this.play, this.slider, this.readout);
    this.mount = byId(container);
    this.mount.hidden = true;
    this.mount.append(this.canvas, this.controls);
  }

  load(clip, orientation = 0) {
    this.pause();
    this.frames = clip.frames;
    this.orientation = orientation;
    this.slider.max = this.frames.length - 1;
    this.window = [0, this.frames.length];
    const points = this.frames.flatMap((frame) => Object.values(frame.joints));
    const xs = points.map((p) => p[0]);
    const ys = points.map((p) => p[1]);
    const left = Math.min(...xs);
    const right = Math.max(...xs);
    const top = Math.min(...ys);
    const bottom = Math.max(...ys);
    const scale = Math.min(520 / Math.max(1, right - left), 270 / Math.max(1, bottom - top));
    this.project = ([x, y]) => [320 + (x - (left + right) / 2) * scale,
                               180 + (y - (top + bottom) / 2) * scale];
    this.mount.hidden = false;
    this.seek(0);
  }

  drawCompass(context) {
    // Image axes are always screen-aligned; the body arrow follows the
    // measured shoulder-line tilt so the two directions can be compared.
    const ox = 56, oy = 48;
    context.save();
    context.lineWidth = 2;
    context.font = "11px system-ui";
    context.strokeStyle = "#9fb8c4";
    context.fillStyle = "#9fb8c4";
    context.beginPath();
    context.moveTo(ox - 20, oy); context.lineTo(ox + 20, oy);
    context.moveTo(ox, oy - 20); context.lineTo(ox, oy + 20);
    context.stroke();
    context.fillText("画面右 +x", ox + 24, oy + 4);
    context.fillText("画面下 +y", ox - 8, oy + 36);
    const angle = (this.orientation ?? 0) * Math.PI / 180;
    context.strokeStyle = "#9ef0cc";
    context.fillStyle = "#9ef0cc";
    context.beginPath();
    context.moveTo(ox, oy);
    context.lineTo(ox + 22 * Math.cos(angle), oy - 22 * Math.sin(angle));
    context.stroke();
    context.fillText("身体右", ox + 26 * Math.cos(angle) - 14, oy - 26 * Math.sin(angle) + 4);
    context.restore();
  }

  segment(start, stop) {
    this.pause();
    this.window = [start, stop];
    this.seek(start);
  }

  seek(index) {
    this.index = index;
    this.slider.value = index;
    const frame = this.frames[index];
    this.readout.textContent = (index + 1) + "/" + this.frames.length + " · " + frame.at + " ms";
    const context = this.canvas.getContext("2d");
    context.fillStyle = "#143239";
    context.fillRect(0, 0, 640, 360);
    context.lineWidth = 1;
    context.strokeStyle = "#2c4b50";
    for (let x = 40; x < 640; x += 40) {
      context.beginPath();
      context.moveTo(x, 0);
      context.lineTo(x, 360);
      context.stroke();
    }
    for (const [a, b] of LINKS) {
      context.beginPath();
      context.moveTo(...this.project(frame.joints[a]));
      context.lineTo(...this.project(frame.joints[b]));
      context.strokeStyle = b === "right_wrist" ? "#fbc994" : "#a0ddcd";
      context.lineWidth = 7;
      context.lineCap = "round";
      context.stroke();
    }
    for (const [name, point] of Object.entries(frame.joints)) {
      context.fillStyle = name === "right_wrist" ? "#fbc994" : "#d3fff0";
      context.beginPath();
      context.arc(...this.project(point), name.endsWith("wrist") ? 9 : 5, 0, Math.PI * 2);
      context.fill();
    }
    this.drawCompass(context);
  }

  pause() {
    clearTimeout(this.timer);
    this.timer = null;
    this.play.textContent = "播放";
  }

  toggle() {
    if (this.timer) return this.pause();
    if (this.index >= this.window[1] - 1) this.seek(this.window[0]);
    this.play.textContent = "暂停";
    this.tick();
  }

  tick() {
    const next = this.index + 1;
    if (next >= this.window[1]) return this.pause();
    const delay = this.frames[next].at - this.frames[this.index].at;
    this.timer = setTimeout(() => {
      this.seek(next);
      this.tick();
    }, delay);
  }
}

const source = new Player("source-player", "源片");
const reference = new Player("reference-player", "参考片");
const student = new Player("student-player", "练习片");

const JOINT_LABELS = {
  left_shoulder: "左肩", right_shoulder: "右肩", left_elbow: "左肘",
  right_elbow: "右肘", left_wrist: "左腕", right_wrist: "右腕", hip: "胯位",
};

function orientationBadge(element, note) {
  if (!note) { element.hidden = true; return; }
  element.hidden = false;
  element.replaceChildren();
  element.append(note.summary,
    node("small", `${note.image_axes}；${note.body_axes}。画面倾角 ${note.image_tilt_deg}°`));
}

function framePanel(element, clipId, frameIndex, title) {
  return run(async () => {
    const response = await fetch("/api/classroom/clips/" + clipId + "/frame", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ index: frameIndex }),
    });
    if (!response.ok) throw new Error((await response.json()).error);
    const detail = await response.json();
    element.hidden = false;
    const head = node("tr");
    for (const text of ["关节", "原图 x", "原图 y", "身体 x", "身体 y"]) head.append(node("th", text));
    const thead = node("thead");
    thead.append(head);
    const tbody = node("tbody");
    for (const joint of detail.joints) {
      const tr = node("tr");
      tr.append(node("td", JOINT_LABELS[joint.id] ?? joint.id),
        node("td", joint.x.toFixed(3)), node("td", joint.y.toFixed(3)),
        node("td", joint.body_x.toFixed(3)), node("td", joint.body_y.toFixed(3)));
      tbody.append(tr);
    }
    const tableNode = node("table");
    tableNode.append(thead, tbody);
    const axisNote = node("p");
    axisNote.className = "axis-note";
    axisNote.textContent = "原图坐标即相机拍下的未旋转方向；身体坐标已转回肩线水平，用于词义判断。";
    element.replaceChildren(
      node("h3", `${title} · 第 ${frameIndex + 1} 帧 · ${detail.at} ms`),
      node("p", `该帧肩线倾角 ${detail.frame_tilt_deg}°，整片朝向 ${detail.orientation_deg}°`),
      node("p", `${detail.image_axes}；${detail.body_axes}。`),
      axisNote, tableNode,
    );
  });
}

function sections(container, rows, player) {
  byId(container).replaceChildren(...rows.map(({ name, start, stop }) =>
    button(name + " · 帧 " + (start + 1) + "–" + stop, () => player.segment(start, stop))));
}

async function showCandidate() {
  const row = state.current.ranking.find((entry) => entry.word.id === byId("candidate").value);
  if (!row) return;
  const clip = await api("/exemplars/" + row.word.id);
  if (row.word.id !== byId("candidate").value) return showCandidate();
  reference.load(clip, row.orientation?.image_tilt_deg ?? 0);
  orientationBadge(byId("candidate-orientation"), row.orientation);
  put("meaning", row.word.label + " · " + row.word.meaning + "。" + row.word.cue);
  byId("evidence").replaceChildren(...row.evidence.map((detail) =>
    button(detail.phase + " · " + detail.label + " · 源片 " + detail.actual + " / 参考 " +
      detail.expected, () => {
      source.segment(...detail.source);
      reference.segment(...detail.reference);
      const badge = byId("evidence-orientation");
      badge.hidden = false;
      badge.replaceChildren();
      badge.append("源片方向：" + detail.source_orientation.summary,
        node("small", "参考片方向：" + detail.reference_orientation.summary +
          "。画面轴（右 +x、下 +y）已统一转回身体轴（右 +x、上 +y）再比较。"));
      framePanel(byId("evidence-frame"), state.current.id, detail.source[0],
        "证据首帧 · 原图方向与身体方向");
    })));
}

async function inspect(id, title, note = "") {
  state.current = await api("/clips/" + id);
  source.load(state.current.clip, state.current.orientation.image_tilt_deg);
  orientationBadge(byId("source-orientation"), state.current.orientation);
  byId("evidence-frame").hidden = true;
  byId("evidence-orientation").hidden = true;
  put("source-title", title);
  put("source-note", note);
  put("source-key", id.slice(0, 12));
  byId("source-key").title = id;
  sections("source-phases", state.current.phases, source);
  fill("candidate", state.current.ranking, (row) => row.word.label + " · " + row.distance,
       (row) => row.word.id);
  byId("rationale").value = "";
  byId("confirmed-word").value = "";
  await showCandidate();
  byId("analysis").hidden = false;
}

function view(which) {
  [source, reference, student].forEach((player) => player.pause());
  for (const name of ["teacher", "student"]) {
    byId(name).hidden = name !== which;
    byId(name + "-tab").setAttribute("aria-pressed", String(name === which));
  }
}

async function showReviews() {
  const records = await api("/reviews" + (byId("misses").checked ? "?misses=1" : ""));
  const rows = records.map((record) => {
    const box = node("article");
    box.className = "record";
    box.append(
      node("h3", "#" + record.id + " · " + record.outcome + " · " + record.word.label),
      node("p", "当时首选：" + (record.proposed?.label ?? "无") + " · " +
           record.clip_id.slice(0, 12) + (record.rationale ? " · " + record.rationale : "")),
      button("回看源片", () => run(() => inspect(record.clip_id, "确认 #" + record.id + " 的源片"))),
      button("生成并打开练习", () => run(async () => {
        const exercise = await api("/exercises", { review_id: record.id });
        await listExercises();
        await openExercise(exercise.id);
        view("student");
        status("练习已就绪");
      })),
    );
    return box;
  });
  byId("reviews").replaceChildren(...(rows.length ? rows : [node("p", "暂无记录")]));
}

async function listExercises() {
  const rows = await api("/exercises");
  fill("exercise-list", rows, (row) => "练习 #" + row.id + " · " + row.clip_id.slice(0, 8),
       (row) => row.id);
  byId("open-exercise").disabled = rows.length === 0;
}

async function openExercise(id) {
  const exercise = await api("/exercises/" + id);
  student.load(await api("/media/" + exercise.clip_id));
  state.exercise = exercise;
  byId("exercise-list").value = exercise.id;
  sections("segments", exercise.segments, student);
  byId("answers").replaceChildren(...exercise.choices.map((choice) =>
    button(choice.label, () => run(async () => {
      const result = await api("/exercises/" + state.exercise.id + "/answer", { choice: choice.id });
      const { answer, contrast } = result;
      byId("feedback").replaceChildren(
        node("h3", result.correct ? "答对了" : "再观察一次"),
        node("p", "确认词义：" + answer.label + "。 " + answer.meaning),
        node("p", answer.label + "：" + answer.cue),
        node("p", contrast.rival.label + "：" + contrast.rival.cue),
        ...contrast.evidence.map((item) => {
          const block = node("div");
          block.append(
            node("p", item.phase + " · " + item.label +
              " · " + item.actual + " / " + item.expected),
            node("p", "源片：" + item.source_orientation.summary +
              " ｜ 参考：" + item.reference_orientation.summary));
          return block;
        }),
      );
    }))));
  put("feedback", "");
}

byId("teacher-tab").onclick = () => view("teacher");
byId("student-tab").onclick = () => run(async () => { await listExercises(); view("student"); });
byId("open-demo").onclick = () => run(async () => {
  const demo = await api("/demos/" + byId("demos").value);
  await inspect(demo.id, demo.title, demo.note);
  status("试片已载入");
});
byId("upload").onchange = (event) => run(async () => {
  const file = event.target.files[0];
  if (!file) return;
  try {
    if (file.size > 1_000_000) throw new Error("骨架文件超过 1 MB");
    const item = await api("/clips", JSON.parse(await file.text()));
    await inspect(item.id, file.name);
    status("骨架短片已导入");
  } finally {
    event.target.value = "";
  }
});
byId("candidate").onchange = () => run(showCandidate);
byId("review-form").onsubmit = (event) => {
  event.preventDefault();
  run(async () => {
    const record = await api("/reviews", {
      clip_id: state.current.id, word_id: byId("confirmed-word").value,
      rationale: byId("rationale").value,
    });
    await showReviews();
    status("已确认 " + record.word.label + " · " + record.outcome);
  });
};
byId("misses").onchange = () => run(showReviews);
byId("open-exercise").onclick = () => run(() => openExercise(byId("exercise-list").value));

run(async () => {
  const catalog = await api("/catalog");
  fill("demos", catalog.demos, (demo) => demo.title, (demo) => demo.id);
  fill("confirmed-word", [{ id: "", label: "选择词义" }, ...catalog.words],
       (word) => word.label, (word) => word.id);
  await showReviews();
});

byId("classroom-open").addEventListener("click", () => {
  source.pause(); reference.pause(); student.pause();
  showClassroom(byId("classroom-desk"),state.current?.id);
});
