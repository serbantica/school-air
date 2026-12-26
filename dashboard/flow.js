// The browser's copy of air/publish.py build() and scripts/refresh.py collect().
// Why it exists: GitHub runs the scheduled refresh hours late, and the page hides every decision
// after 3 hours. When the published file is old, the page fetches the same forecasts itself.
// Thresholds, stations and weights are read from the same settings.json and forecaster.json;
// tests/test_browser_flow.py fails if this file and the Python ever disagree.
(() => {
  const HOUR = 36e5;
  const AIR = "https://air-quality-api.open-meteo.com";
  const MET = "https://historical-forecast-api.open-meteo.com";
  const MET_VARS = ["temperature_2m", "wind_speed_10m", "precipitation", "shortwave_radiation"];
  const AIR_VARS = ["nitrogen_dioxide", "pm2_5", "pm10", "ozone"];
  const mean = (x) => x.reduce((a, b) => a + b, 0) / x.length;
  const sum = (x) => x.reduce((a, b) => a + b, 0);

  function localClock(timezone) {
    const f = new Intl.DateTimeFormat("en-CA", { timeZone: timezone, hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit" });
    const seen = new Map();
    return (ms) => {
      if (!seen.has(ms)) {
        const p = Object.fromEntries(f.formatToParts(ms).map((x) => [x.type, x.value]));
        seen.set(ms, { day: `${p.year}-${p.month}-${p.day}`, hour: Number(p.hour) });
      }
      return seen.get(ms);
    };
  }

  const addDay = (day) => new Date(Date.parse(day + "T00:00:00Z") + 24 * HOUR).toISOString().slice(0, 10);
  const weekday = (day) => new Date(day + "T00:00:00Z").getUTCDay(); // 0 = Sunday

  function nextSchoolMorning(now, settings, local) {
    const t = local(now);
    let day = t.hour <= Math.max(...settings.window_hours) ? t.day : addDay(t.day);
    while (weekday(day) === 0 || weekday(day) === 6) day = addDay(day);
    return day;
  }

  function risk(row, m, settings) {
    const log = (v) => Math.log1p(Math.max(0, v));
    const dayOfYear = (Date.parse(row.day + "T00:00:00Z") - Date.parse(row.day.slice(0, 4) + "-01-01T00:00:00Z")) / (24 * HOUR) + 1;
    const angle = 2 * Math.PI * dayOfYear / 365;
    const f = {
      log_cams_no2: log(row.cams_no2), log_cams_no2_early: log(row.cams_no2_early), log_cams_pm2_5: log(row.cams_pm2_5),
      cams_o3: row.cams_o3, log_wind: log(row.wind), temp: row.temp, log_sun: log(row.sun),
      wind_if_rain: row.rain > 0 ? log(row.wind) : 0,
      season_cos: Math.cos(angle), season_sin: Math.sin(angle), friday: weekday(row.day) === 5 ? 1 : 0,
    };
    for (const s of settings.stations) f["is_" + s.code] = row.code === s.code ? 1 : 0;
    let z = m.intercept;
    for (const [k, [w, avg, scale]] of Object.entries(m.weights)) z += w * (f[k] - avg) / scale;
    const p = 1 / (1 + Math.exp(-z));
    if (!Number.isFinite(p)) throw new Error("the forecaster gave no number");
    return p;
  }

  function freshnessProblems(feeds, now, limits) {
    const out = [];
    for (const [name, f] of Object.entries(feeds)) {
      if (!f || !f.values.length || f.values.some((v) => v == null)) { out.push(`${name}: missing values`); continue; }
      for (const [label, t, hours] of [["fetched", f.fetched_at, limits.fetch], ["data", f.data_time, limits.forecast_run]]) {
        if (t == null) out.push(`${name}: no ${label} time`);
        else if (t > now + HOUR / 6) out.push(`${name}: ${label} time is in the future`);
        else if (now - t > hours * HOUR) out.push(`${name}: ${label} time older than ${hours} h`);
      }
    }
    return out;
  }

  function when(t) {
    if (!t) return null;
    const ms = Date.parse(t);
    if (Number.isNaN(ms)) throw new Error("unreadable time");
    return ms;
  }

  // raw: { air: { fetched_at, run_time, data: [per station] }, weather: { ... } }; now: milliseconds.
  function build(raw, now, model, settings) {
    const local = localClock(settings.timezone), win = settings.window_hours, m = model.model_only;
    const day = nextSchoolMorning(now, settings, local), here = local(now);
    const series = (data, name) => {
      if (!Array.isArray(data.hourly[name])) throw new Error("no " + name);
      const at = new Map();
      data.hourly.time.forEach((t, i) => { const k = local(Date.parse(t + "Z")); at.set(k.day + "|" + k.hour, data.hourly[name][i]); });
      return at;
    };
    const pick = (at, hours) => hours.map((h) => at.get(day + "|" + h));
    const feeds = { "air quality forecast": null, "weather forecast": null };
    const rows = {}, current = {}, met = {};
    try {
      const w = raw.weather;
      for (const k of MET_VARS) met[k] = pick(series(w.data, k), win);
      feeds["weather forecast"] = { fetched_at: when(w.fetched_at), data_time: when(w.run_time), values: Object.values(met).flat() };
    } catch { /* stays null: "missing values" */ }
    try {
      const a = raw.air, values = [];
      if (a.data.length !== settings.stations.length) throw new Error("stations missing");
      settings.stations.forEach((st, i) => {
        const q = Object.fromEntries(AIR_VARS.map((k) => [k, series(a.data[i], k)]));
        const b = Object.fromEntries(AIR_VARS.map((k) => [k, pick(q[k], win)]));
        b.early = pick(q.nitrogen_dioxide, settings.early_hours);
        values.push(...Object.values(b).flat());
        const at = here.day + "|" + here.hour;
        current[st.code] = { no2: q.nitrogen_dioxide.get(at), pm2_5: q.pm2_5.get(at), pm10: q.pm10.get(at) };
        rows[st.code] = b;
      });
      feeds["air quality forecast"] = { fetched_at: when(a.fetched_at), data_time: when(a.run_time), values };
    } catch { /* stays null */ }

    const problems = freshnessProblems(feeds, now, settings.freshness_hours);
    const hour = new Date(Math.floor(now / HOUR) * HOUR).toISOString();
    const stations = settings.stations.map((st) => {
      let level = "insufficient", p = null, figures = [];
      if (!problems.length) {
        const b = rows[st.code];
        p = risk({
          code: st.code, day, cams_no2: Math.max(...b.nitrogen_dioxide), cams_no2_early: mean(b.early), cams_pm2_5: Math.max(...b.pm2_5),
          cams_o3: mean(b.ozone), wind: mean(met.wind_speed_10m), temp: mean(met.temperature_2m), rain: sum(met.precipitation), sun: mean(met.shortwave_radiation),
        }, m, settings);
        level = p >= m.indoors_at ? "indoors" : p >= m.no_sport_at ? "no_sport" : "fine";
        figures = Object.entries(current[st.code]).filter(([, v]) => v != null).map(([pollutant, value]) => (
          { station: st.id, pollutant, value, unit: "µg/m³", time: hour, source: "CAMS Europe via Open-Meteo", kind: "model" }));
      }
      return { id: st.id, area: st.area, lat: st.lat, lon: st.lon, level, decision: settings.decisions[level], risk: p, figures };
    });
    return {
      generated_at: new Date(now).toISOString(), school_morning: day, window: [Math.min(...win), Math.max(...win) + 1],
      stale_after_hours: settings.freshness_hours.fetch, mode: "model_only", approval: "unapproved", problems, stations,
    };
  }

  async function getJson(url) {
    const r = await fetch(url, { cache: "no-store", signal: AbortSignal.timeout(20000) });
    if (!r.ok) throw new Error(`${r.status} from ${new URL(url, location.href).host}`);
    return r.json();
  }

  async function feed(base, path, query, runModel) {
    const [data, meta] = await Promise.all([getJson(`${base}${path}?${new URLSearchParams(query)}`), getJson(`${base}/data/${runModel}/static/meta.json`)]);
    return { data, run_time: new Date(meta.last_run_initialisation_time * 1000).toISOString(), fetched_at: new Date().toISOString() };
  }

  // Throws if any request fails, so a failed attempt never replaces what the page already has.
  async function refresh() {
    const [settings, model] = await Promise.all([getJson("settings.json"), getJson("forecaster.json")]);
    const st = settings.stations, span = { timezone: "GMT", past_days: 1, forecast_days: 4 };
    const [air, weather] = await Promise.all([
      feed(AIR, "/v1/air-quality", { latitude: st.map((s) => s.lat).join(), longitude: st.map((s) => s.lon).join(), hourly: AIR_VARS.join(), domains: "cams_europe", ...span }, "cams_europe"),
      feed(MET, "/v1/forecast", { latitude: 44.43, longitude: 26.10, hourly: MET_VARS.join(), models: "icon_eu", ...span }, "dwd_icon_eu"),
    ]);
    return build({ air, weather }, Date.now(), model, settings);
  }

  globalThis.SchoolAir = { build, refresh };
})();
