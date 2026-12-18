const byId = (id) => document.getElementById(id);
const integer = new Intl.NumberFormat("en");
const decimal = new Intl.NumberFormat("en", { maximumFractionDigits: 1 });
const monthFormat = new Intl.DateTimeFormat("en", { month: "short", year: "numeric", timeZone: "UTC" });
const types = [
  ["home", "Home", "#167765"],
  ["observation", "Observation", "#5273a1"],
  ["emergency_transfer", "Emergency transfer", "#b25346"],
  ["specialist_referral", "Specialist referral", "#b18441"],
  ["left_before_evaluation", "Left before evaluation", "#78558d"],
  ["unknown", "Unknown", "#738178"],
];

const facilityFilter = byId("facility");
const symptomFilter = byId("symptom");
const trendCanvas = byId("trend-chart");
let facilities = [];
let monthly = [];
let months = [];
let trend = [];
let diagnosisRequest = 0;

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function facilityName(facility) {
  return facility.facility_id ?? "Unknown facility";
}

function nameLabel(name) {
  return name.charAt(0).toUpperCase() + name.slice(1);
}

function readMonth(month) {
  return monthFormat.format(new Date(`${month}-01T00:00:00Z`));
}

function percent(part, total) {
  return total ? (100 * part) / total : 0;
}

async function getData(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`Dashboard request failed (${response.status})`);
  return response.json();
}

function monthRange(data) {
  const keys = [...new Set(data.map((row) => row.month))].sort();
  if (!keys.length) return [];
  const sequence = [];
  const date = new Date(`${keys[0]}-01T00:00:00Z`);
  const last = keys.at(-1);
  while (date.toISOString().slice(0, 7) <= last) {
    sequence.push(date.toISOString().slice(0, 7));
    date.setUTCMonth(date.getUTCMonth() + 1);
  }
  return sequence;
}

function drawTrend() {
  const { clientWidth: width, clientHeight: height } = trendCanvas;
  if (!width || !height || !trend.length) return;
  const ratio = window.devicePixelRatio || 1;
  trendCanvas.width = Math.round(width * ratio);
  trendCanvas.height = Math.round(height * ratio);
  const context = trendCanvas.getContext("2d");
  context.scale(ratio, ratio);
  context.font = "12px system-ui, sans-serif";

  const rawStep = Math.max(1, Math.max(...trend.map((row) => row.count)) / 4);
  const unit = 10 ** Math.floor(Math.log10(rawStep));
  const step = Math.ceil(rawStep / unit) * unit;
  const peak = step * 4;
  const left = Math.ceil(context.measureText(integer.format(peak)).width) + 10;
  const right = width - 7;
  const top = 13;
  const bottom = height - 27;
  const x = (index) => trend.length === 1
    ? (left + right) / 2
    : left + (index * (right - left)) / (trend.length - 1);
  const y = (count) => bottom - (count * (bottom - top)) / peak;

  context.strokeStyle = "#dce6df";
  context.fillStyle = "#4a6056";
  context.textAlign = "right";
  context.textBaseline = "middle";
  for (let count = 0; count <= peak; count += step) {
    const height = y(count);
    context.beginPath();
    context.moveTo(left, height);
    context.lineTo(right, height);
    context.stroke();
    context.fillText(integer.format(count), left - 8, height);
  }

  context.beginPath();
  trend.forEach((row, index) => {
    if (index === 0) context.moveTo(x(index), y(row.count));
    else context.lineTo(x(index), y(row.count));
  });
  context.strokeStyle = "#167765";
  context.lineWidth = 2.5;
  context.lineJoin = "round";
  context.stroke();

  context.fillStyle = "#167765";
  trend.forEach((row, index) => {
    context.beginPath();
    context.arc(x(index), y(row.count), 2.35, 0, Math.PI * 2);
    context.fill();
  });

  const intervals = Math.min(width < 440 ? 2 : 4, trend.length - 1);
  for (let tick = 0; tick <= intervals; tick += 1) {
    const index = intervals ? Math.round((tick * (trend.length - 1)) / intervals) : 0;
    context.textAlign = intervals === 0 ? "center" : tick === 0 ? "left" : tick === intervals ? "right" : "center";
    context.fillStyle = "#4a6056";
    context.fillText(readMonth(trend[index].month), x(index), height - 12);
  }
}

function renderTrend() {
  const selected = facilities[facilityFilter.value];
  const selectedRows = selected ? monthly.filter((row) => row.facility_id === selected.facility_id) : monthly;
  const undated = selected
    ? selected.undated_encounters
    : facilities.reduce((sum, facility) => sum + facility.undated_encounters, 0);
  const counts = new Map();
  for (const row of selectedRows) counts.set(row.month, (counts.get(row.month) ?? 0) + row.encounters);
  trend = selectedRows.length ? months.map((month) => ({ month, count: counts.get(month) ?? 0 })) : [];
  const dated = trend.reduce((sum, row) => sum + row.count, 0);
  trendCanvas.hidden = !trend.length;
  byId("trend-empty").hidden = Boolean(trend.length);
  byId("trend-details").hidden = !trend.length;
  byId("trend-note").textContent = `${integer.format(dated)} dated encounters · ${integer.format(undated)} without a visit date`;
  byId("trend-table").replaceChildren(...trend.map((row) => {
    const tableRow = node("tr");
    const month = node("th", readMonth(row.month));
    month.scope = "row";
    tableRow.append(month, node("td", integer.format(row.count)));
    return tableRow;
  }));
  drawTrend();
}

function bar(label, value, width, note) {
  const item = node("li");
  const heading = node("div", undefined, "bar-label");
  heading.append(node("span", label), node("span", value, "bar-value"));
  const track = node("div", undefined, "bar-track");
  track.setAttribute("aria-hidden", "true");
  const fill = node("span");
  fill.style.width = `${width}%`;
  track.append(fill);
  item.append(heading, track);
  if (note) item.append(node("small", note));
  return item;
}

function renderFacilities() {
  byId("disposition-legend").replaceChildren(...types.map(([, label, color]) => {
    const item = node("li");
    const swatch = node("span", undefined, "swatch");
    swatch.style.background = color;
    swatch.setAttribute("aria-hidden", "true");
    item.append(swatch, node("span", label));
    return item;
  }));
  const header = node("tr");
  for (const label of ["Facility", ...types.map(([, label]) => label)]) {
    const cell = node("th", label);
    cell.scope = "col";
    header.append(cell);
  }
  const head = node("thead");
  head.append(header);
  const body = node("tbody");
  const stacks = [];
  const longest = Math.max(1, ...facilities.map((facility) => facility.average_minutes ?? 0));
  const durations = [];
  for (const facility of facilities) {
    const label = facilityName(facility);
    const row = node("div", undefined, "stacked-row");
    const heading = node("div", undefined, "bar-label");
    heading.append(node("span", label), node("span", `${integer.format(facility.encounters)} visits`, "bar-value"));
    const track = node("div", undefined, "stacked-bar");
    track.setAttribute("aria-hidden", "true");
    const tableRow = node("tr");
    const name = node("th", label);
    name.scope = "row";
    tableRow.append(name);
    for (const [key, category, color] of types) {
      const count = facility.dispositions[key];
      const share = percent(count, facility.encounters);
      if (count) {
        const segment = node("span");
        segment.style.width = `${share}%`;
        segment.style.background = color;
        segment.title = `${category} · ${integer.format(count)} visits (${decimal.format(share)}%)`;
        track.append(segment);
      }
      tableRow.append(node("td", `${integer.format(count)} (${decimal.format(share)}%)`));
    }
    row.append(heading, track);
    stacks.push(row);
    body.append(tableRow);

    const minutes = facility.average_minutes;
    durations.push(bar(
      label,
      minutes === null ? "—" : `${decimal.format(minutes)} min`,
      percent(minutes ?? 0, longest),
      `${integer.format(facility.valid_durations)} of ${integer.format(facility.encounters)} visits`,
    ));
  }
  byId("dispositions").replaceChildren(...stacks);
  byId("disposition-table").replaceChildren(head, body);
  byId("durations").replaceChildren(...durations);
}

async function loadDiagnoses() {
  const message = byId("diagnosis-message");
  const retry = byId("retry-diagnoses");
  const bars = byId("diagnoses");
  const note = byId("diagnosis-note");
  const request = ++diagnosisRequest;
  const symptom = symptomFilter.value;
  retry.hidden = true;
  bars.replaceChildren();
  note.textContent = "";
  message.hidden = false;
  if (!symptom) {
    message.textContent = "No documented symptoms are available.";
    return;
  }
  message.textContent = "Loading diagnoses…";
  try {
    const result = await getData(`/api/dashboard/diagnoses?${new URLSearchParams({ symptom })}`);
    if (request !== diagnosisRequest) return;
    const displayed = result.diagnoses.slice(0, 5);
    const other = result.diagnoses.slice(5).reduce((sum, row) => sum + row.encounters, 0);
    if (other) displayed.push({ diagnosis: "other documented diagnoses", encounters: other });
    bars.replaceChildren(...displayed.map((row) => {
      const share = percent(row.encounters, result.encounters);
      return bar(nameLabel(row.diagnosis), `${integer.format(row.encounters)} · ${decimal.format(share)}%`, share);
    }));
    message.hidden = Boolean(displayed.length);
    if (!displayed.length) message.textContent = "No working diagnoses are recorded for this symptom.";
    note.textContent = `${integer.format(result.encounters)} encounters with ${result.symptom} · ${integer.format(result.without_diagnosis)} without a diagnosis`;
  } catch {
    if (request !== diagnosisRequest) return;
    message.textContent = "Diagnosis data could not be loaded.";
    retry.hidden = false;
  }
}

async function loadDashboard() {
  const state = byId("overview-state");
  const message = byId("overview-message");
  const retry = byId("retry-dashboard");
  const dashboard = byId("dashboard");
  state.hidden = false;
  retry.hidden = true;
  message.textContent = "Loading dashboard data…";
  try {
    const data = await getData("/api/dashboard/overview");
    facilities = data.facilities;
    monthly = data.monthly;
    months = monthRange(monthly);
    if (!facilities.length) {
      message.textContent = "No encounters are available in the loaded data.";
      return;
    }

    byId("metric-encounters").textContent = integer.format(facilities.reduce((n, row) => n + row.encounters, 0));
    byId("metric-facilities").textContent = integer.format(facilities.filter((row) => row.facility_id !== null).length);
    byId("metric-durations").textContent = integer.format(facilities.reduce((n, row) => n + row.valid_durations, 0));
    byId("date-range").hidden = !months.length;
    if (months.length) {
      const first = readMonth(months[0]);
      byId("date-label").textContent = months.length === 1 ? first : `${first} – ${readMonth(months.at(-1))}`;
    }

    facilityFilter.replaceChildren(new Option("All facilities", "all"), ...facilities.map(
      (facility, index) => new Option(facilityName(facility), String(index)),
    ));
    symptomFilter.replaceChildren(...data.symptoms.map(
      (row) => new Option(`${nameLabel(row.symptom)} (${integer.format(row.encounters)})`, row.symptom),
    ));
    symptomFilter.disabled = !data.symptoms.length;
    state.hidden = true;
    dashboard.hidden = false;
    renderTrend();
    renderFacilities();
    loadDiagnoses();
  } catch {
    state.hidden = false;
    dashboard.hidden = true;
    message.textContent = "Dashboard data could not be loaded.";
    retry.hidden = false;
  }
}

facilityFilter.addEventListener("change", renderTrend);
symptomFilter.addEventListener("change", loadDiagnoses);
byId("retry-dashboard").addEventListener("click", loadDashboard);
byId("retry-diagnoses").addEventListener("click", loadDiagnoses);
new ResizeObserver(drawTrend).observe(trendCanvas);
loadDashboard();
