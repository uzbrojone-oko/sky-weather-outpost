"""Self-contained local weather dashboard served by the API."""

DASHBOARD_HTML = r"""<!doctype html>
<html lang="pl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Sky Weather Outpost</title>
<link rel="icon" type="image/png" href="/static/icons/radio-station.png">
<script>
(() => {
  let savedTheme = null;
  try {
    savedTheme = localStorage.getItem("swo-theme");
  } catch (_error) {
    // Use the system preference when browser storage is unavailable.
  }
  const validSavedTheme = savedTheme === "dark" || savedTheme === "light";
  const systemPrefersDark = window.matchMedia &&
    window.matchMedia("(prefers-color-scheme: dark)").matches;
  document.documentElement.dataset.theme = validSavedTheme
    ? savedTheme
    : systemPrefersDark ? "dark" : "light";
})();
</script>
<style>
:root{
 color-scheme:light;
 --text:#14231f;
 --page-bg:#f3f6f2;
 --page-glow:#e4f0e7;
 --muted:#718079;
 --line:#e4eae5;
 --green:#26785f;
 --green-soft:#e6f2eb;
 --blue:#5b82a8;
 --panel:#ffffff;
 --shadow:0 12px 36px #173b2810;
 --brand-text:#37584a;
 --brand-bg:#1f654e;
 --live-text:#66766e;
 --pulse:#45a77c;
 --pulse-shadow:#45a77c20;
 --control-border:#dfe7e0;
 --control-bg:#ffffff;
 --control-text:#244236;
 --control-hover:#f3f7f4;
 --period-bg:#e8ede8;
 --period-text:#66756d;
 --period-hover:#183d30;
 --period-active-bg:#ffffff;
 --period-active-text:#205b47;
 --period-active-shadow:0 2px 7px #183d3018;
 --notice-bg:#fff3e9;
 --notice-text:#87552e;
 --panel-border:#e6ece6;
 --humidity-soft:#eaf0f7;
 --dewpoint-soft:#f0eee6;
 --card-label:#65756d;
 --card-unit:#53645b;
 --card-foot:#718079;
 --legend:#839088;
 --gridline:#e9eeea;
 --axis:#718079;
 --midnight:#aab9b0;
 --zero-line:#76867d;
 --range:#dceee4;
 --tooltip-border:#dfe8e1;
 --tooltip-shadow:0 8px 24px #173b2820;
 --tooltip-text:#38564a;
 --tooltip-strong:#14231f;
 --empty:#718079;
 --footer:#718079;
 --battery-low:#a33b32; --transit-luck:#94720c; --transit-luck-soft:#f7f0d7;
 --battery-unknown:#718079;
 --focus:#26785f;
 font-family:Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;
 color:var(--text);
 background:var(--page-bg);
 font-synthesis:none;
 text-rendering:optimizeLegibility
}
:root[data-theme="dark"]{
 color-scheme:dark;
 --text:#e4eee8;
 --page-bg:#111914;
 --page-glow:#1b3025;
 --muted:#a5b5ab;
 --line:#33443a;
 --green:#71c6a1;
 --green-soft:#1e392c;
 --blue:#86afe0;
 --panel:#1a241e;
 --shadow:0 12px 36px #00000040;
 --brand-text:#c2d8ca;
 --brand-bg:#1f654e;
 --live-text:#afbeb5;
 --pulse:#58bf8c;
 --pulse-shadow:#58bf8c30;
 --control-border:#405349;
 --control-bg:#1a241e;
 --control-text:#d5e2d9;
 --control-hover:#25372c;
 --period-bg:#202c25;
 --period-text:#b3c0b7;
 --period-hover:#e4eee8;
 --period-active-bg:#31473a;
 --period-active-text:#e7f3eb;
 --period-active-shadow:0 2px 7px #00000040;
 --notice-bg:#3c2e20;
 --notice-text:#e7c39d;
 --panel-border:#2e3d33;
 --humidity-soft:#26364b;
 --dewpoint-soft:#343328;
 --card-label:#c0cec5;
 --card-unit:#c2d0c7;
 --card-foot:#a5b5ab;
 --legend:#a5b5ab;
 --gridline:#334139;
 --axis:#a5b5ab;
 --midnight:#596b60;
 --zero-line:#84948a;
 --range:#254638;
 --tooltip-border:#405349;
 --tooltip-shadow:0 8px 24px #00000055;
 --tooltip-text:#c7d7cd;
 --tooltip-strong:#edf4ef;
 --empty:#a5b5ab;
 --footer:#a5b5ab;
 --battery-low:#f08d82; --transit-luck:#e0c46a; --transit-luck-soft:#3c3520;
 --battery-unknown:#a5b5ab;
 --focus:#83caa5
}
*{box-sizing:border-box}body{margin:0;min-height:100vh;background:radial-gradient(ellipse at 84% 0%,var(--page-glow) 0,transparent 33rem),var(--page-bg)}
button{font:inherit}.shell{max-width:1220px;margin:auto;padding:34px 28px 48px}
.topbar{display:flex;align-items:center;justify-content:space-between;margin-bottom:38px}
.topbar-actions{display:flex;align-items:center;gap:16px}
.theme-toggle{display:inline-flex;align-items:center;gap:7px;padding:7px 11px;border:1px solid var(--control-border);border-radius:10px;background:var(--control-bg);color:var(--control-text);cursor:pointer;font-size:12px;font-weight:650;transition:.15s}
.theme-toggle:hover{background:var(--control-hover)}
.theme-toggle:focus-visible{outline:3px solid var(--focus);outline-offset:2px}
.theme-toggle span:first-child{font-size:15px;line-height:1}
.brand{display:flex;align-items:center;gap:11px;font-weight:750;letter-spacing:.08em;font-size:13px;color:var(--brand-text)}
.brand-mark{width:34px;height:34px;display:grid;place-items:center}.brand-mark img{width:34px;height:34px;object-fit:contain;display:block}
.brand-mark svg{width:22px;height:22px}.live{display:flex;align-items:center;gap:8px;color:var(--live-text);font-size:13px}
.pulse{width:8px;height:8px;background:var(--pulse);border-radius:50%;box-shadow:0 0 0 4px var(--pulse-shadow)}
.heading{display:flex;justify-content:space-between;align-items:flex-end;gap:24px;margin-bottom:26px}
.eyebrow{font-size:12px;letter-spacing:.12em;text-transform:uppercase;color:var(--green);font-weight:750;margin:0 0 9px}
h1{font-size:clamp(30px,4vw,43px);letter-spacing:-.045em;margin:0;font-weight:720;line-height:1.05}
.subtitle{color:var(--muted);margin:10px 0 0;font-size:15px}.sensor-picker{display:flex;align-items:center;gap:8px;margin-top:12px;color:var(--muted);font-size:13px}.sensor-picker[hidden]{display:none}.sensor-picker select{max-width:100%;padding:7px 10px;border:1px solid var(--control-border);border-radius:9px;background:var(--panel);color:var(--control-text);font:inherit}
.periods{display:flex;gap:4px;background:var(--period-bg);border:1px solid var(--control-border);padding:4px;border-radius:13px;flex-shrink:0}
.periods button{border:0;border-radius:9px;padding:9px 14px;color:var(--period-text);background:transparent;cursor:pointer;font-size:13px;font-weight:650;transition:.15s}
.periods button:hover{color:var(--period-hover)}.periods button[aria-pressed=true]{background:var(--panel);color:var(--period-active-text);box-shadow:var(--period-active-shadow)}
.notice{display:none;margin:0 0 18px;padding:12px 15px;border-radius:12px;background:var(--notice-bg);color:var(--notice-text);font-size:14px}
.cards{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;margin-bottom:18px}
.card,.panel{background:var(--panel);border:1px solid var(--panel-border);border-radius:18px;box-shadow:var(--shadow)}
.card{padding:20px 22px;min-height:126px;position:relative;overflow:hidden}
.card:after{content:"";position:absolute;width:110px;height:110px;border-radius:50%;right:-33px;top:-34px;background:var(--green-soft)}
.card.humidity:after{background:var(--humidity-soft)}.card.dewpoint:after{background:var(--dewpoint-soft)}
.card-label{position:relative;z-index:1;color:var(--card-label);font-size:13px;font-weight:630}
.card-value{position:relative;z-index:1;margin-top:11px;font-size:34px;font-weight:730;letter-spacing:-.05em}
.card-value small{font-size:18px;letter-spacing:0;font-weight:600;color:var(--card-unit);margin-left:3px}
.card-foot{position:relative;z-index:1;margin-top:5px;color:var(--card-foot);font-size:12px}
.panel{padding:20px 22px 16px;margin-bottom:16px}
.panel-head{display:flex;align-items:center;justify-content:space-between;gap:12px}
.panel-title{margin:0;font-size:16px;font-weight:700;letter-spacing:-.015em}
.legend{font-size:12px;color:var(--legend);display:flex;align-items:center;gap:7px}
.legend i{display:inline-block;width:19px;height:3px;background:var(--green);border-radius:3px}
.graph{height:250px;margin-top:9px;position:relative}
.graph svg{width:100%;height:100%;overflow:visible}
.gridline{stroke:var(--gridline);stroke-width:1}.axis-label{fill:var(--axis);font-size:11px;font-family:inherit}.midnight-line{stroke:var(--midnight);stroke-width:1;stroke-dasharray:4 4}
.zero-line{stroke:var(--zero-line);stroke-width:1.5;stroke-dasharray:6 5}.range{fill:var(--range);opacity:.8}.range-bar{stroke:var(--range);stroke-width:6;stroke-linecap:round}.line{fill:none;stroke:var(--green);stroke-width:2.6;stroke-linecap:round;stroke-linejoin:round}
.dot{fill:var(--panel);stroke:var(--green);stroke-width:2}.dot:focus-visible{stroke-width:3.5;outline:none}.chart-tooltip{position:absolute;z-index:3;max-width:min(260px,calc(100% - 16px));padding:8px 10px;border:1px solid var(--tooltip-border);border-radius:9px;background:var(--panel);box-shadow:0 8px 24px var(--tooltip-shadow);color:var(--tooltip-text);font-size:12px;line-height:1.5;pointer-events:none;white-space:normal}.chart-tooltip strong{display:block;color:var(--text);font-size:12px}.empty{height:100%;display:grid;place-items:center;color:var(--empty);font-size:14px}
.footer{display:flex;justify-content:space-between;gap:12px;color:var(--footer);font-size:12px;padding:10px 3px}
.footer a{color:inherit;text-underline-offset:2px}.footer a:hover{color:var(--text)}
.footer strong{color:var(--card-label);font-weight:600}.data-status{color:var(--card-label)}.battery-ok{color:var(--green)}.battery-low{color:var(--battery-low)}.battery-unknown{color:var(--axis)}
.transit-board{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px;margin-top:14px}
.transit-favorite{padding:16px 18px;border:1px solid var(--panel-border);border-radius:13px;background:var(--page-bg)}
.transit-favorite-title{display:flex;align-items:baseline;gap:9px;margin:0 0 12px;font-size:14px;font-weight:700}
.transit-line-number{color:var(--green);font-size:18px;font-weight:800;letter-spacing:-.04em}
.transit-departure{display:grid;grid-template-columns:auto 1fr;align-items:center;gap:12px;padding:8px 0;border-top:1px solid var(--line)}
.transit-departure:first-child{border-top:0}.transit-time{font-size:20px;font-weight:730;letter-spacing:-.04em;white-space:nowrap}
.transit-detail{color:var(--muted);font-size:12px;line-height:1.55}.transit-source{color:var(--green);font-weight:650}
.transit-delay{color:var(--text);font-weight:750}
.transit-message{color:var(--muted);font-size:13px;padding:8px 0}
.transit-leave-hint{display:inline-block;margin-top:3px;padding:4px 8px;border-radius:999px;background:var(--green-soft);color:var(--green);font-size:12px;font-weight:750}
.transit-leave-hint--urgent{display:block;padding:2px 0;border-radius:0;background:transparent;color:var(--battery-low);font-weight:700}.transit-leave-hint--luck{background:var(--transit-luck-soft);color:var(--transit-luck)}
 [hidden]{display:none!important}.view-tabs{display:flex;gap:6px;margin:-18px 0 28px}.view-tabs button{border:1px solid var(--control-border);border-radius:10px;padding:9px 14px;background:var(--control-bg);color:var(--control-text);cursor:pointer;font-size:13px;font-weight:700}.view-tabs button[aria-pressed=true]{background:var(--green-soft);border-color:var(--green);color:var(--green)}.view-tabs button[hidden]{display:none}
.home-heading{margin-bottom:20px}.home-status{margin:-8px 0 16px;color:var(--muted);font-size:12px}.home-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:16px}.home-card{padding:20px 22px;background:var(--panel);border:1px solid var(--panel-border);border-radius:18px;box-shadow:var(--shadow)}.home-card-title-row{display:flex;align-items:center;justify-content:space-between;gap:12px;margin:0 0 14px}.home-card-title-block{display:flex;min-width:0;flex-direction:column;gap:3px}.home-card-subtitle{color:var(--muted);font-size:12px;line-height:1.2;font-style:italic}.home-card h2{margin:0;font-size:17px}.home-card-title--scientific{font-style:italic}.home-comfort{font-size:16px;line-height:1.2;white-space:nowrap;letter-spacing:.02em}.home-comfort-row{display:flex;flex-direction:column;align-items:flex-start;gap:5px;padding:10px 0 16px;margin-bottom:8px;border-top:1px solid var(--line)}.home-comfort--good{color:var(--green)}.home-comfort--neutral{color:var(--transit-luck)}.home-comfort--poor{color:var(--battery-low)}.home-card-status{margin:-7px 0 12px;color:var(--muted);font-size:12px}.home-metric{display:grid;grid-template-columns:1fr auto;gap:6px 12px;align-items:baseline;padding:10px 0;border-top:1px solid var(--line)}.home-metric-label{position:relative;display:inline-flex;align-items:center;color:var(--card-label);font-size:13px}.home-info-trigger{display:inline-grid;place-items:center;width:16px;height:16px;margin-left:6px;padding:0;border:1px solid var(--control-border);border-radius:50%;background:var(--control-bg);color:var(--muted);font:inherit;font-size:10px;line-height:1;cursor:help;vertical-align:1px}.home-info-trigger:focus-visible{outline:2px solid var(--focus);outline-offset:2px}.home-tooltip{display:none;position:absolute;left:0;top:calc(100% + 7px);width:min(280px,calc(100vw - 48px));padding:10px 12px;border:1px solid var(--panel-border);border-radius:10px;background:var(--panel);box-shadow:var(--shadow);color:var(--text);font-size:12px;font-weight:450;line-height:1.45;white-space:normal;z-index:20}.home-metric-label:hover .home-tooltip,.home-info-trigger:focus-visible+.home-tooltip{display:block}.home-card:has(.home-metric-label:hover),.home-card:focus-within{z-index:4}.home-metric-value{font-size:18px;font-weight:750;white-space:nowrap}.home-guidance{grid-column:1/-1;color:var(--muted);font-size:12px;line-height:1.45}.home-gauge{grid-column:1/-1;margin:4px 0 2px}.home-gauge-track{position:relative;display:flex;height:12px;margin:12px 0 8px;overflow:visible;border-radius:999px}.home-gauge-band{height:100%}.home-gauge-band:first-child{border-radius:999px 0 0 999px}.home-gauge-band:nth-last-child(2){border-radius:0 999px 999px 0}.home-gauge-band--good{background:#3da982}.home-gauge-band--caution{background:#e5ad43}.home-gauge-band--high{background:#d76363}.home-gauge-band--critical{background:#c64f58}.home-gauge-band--temperature{background:linear-gradient(90deg,#739fd3 0%,#57b89a 50%,#e0ad4a 75%,#d76363 100%)}.home-gauge-band--neutral{background:linear-gradient(90deg,#748b98,#8eb6bf)}.home-gauge-band--soil{background:linear-gradient(90deg,#a77950,#83aa70)}.home-gauge-marker{position:absolute;left:var(--gauge-marker);top:-9px;width:0;height:0;transform:translateX(-50%);border-right:5px solid transparent;border-left:5px solid transparent;border-top:8px solid var(--text)}.home-gauge-scale{position:relative;height:14px;color:var(--muted);font-size:10px;line-height:1.2}.home-gauge-scale span{position:absolute;transform:translateX(-50%);white-space:nowrap}.home-gauge-scale span:first-child{transform:none}.home-gauge-scale span:last-child{transform:translateX(-100%)}.home-guidance--warning{color:var(--battery-low);font-weight:700}.home-guidance--notice{color:var(--transit-luck);font-weight:700}.home-guidance--ok{color:var(--green)}.home-history-toolbar{align-items:flex-start}.home-history-toolbar p{margin:6px 0 0;color:var(--muted);font-size:12px}.home-air-devices{display:grid;gap:16px;margin-top:12px}.home-air-device{min-width:0}.home-air-device h3{margin:0 0 10px;font-size:14px}.home-air-charts{display:grid;grid-template-columns:minmax(0,1fr);gap:16px}.home-air-chart{min-width:0;padding:16px 18px 12px;border:1px solid var(--panel-border);border-radius:14px;background:var(--page-bg)}.home-air-chart h4{margin:0;font-size:14px}.home-air-chart .graph{height:250px}#homeAirHistoryPanel{margin-top:16px}.home-note{margin-top:8px;color:var(--muted);font-size:11px}.home-empty{padding:20px;background:var(--panel);border:1px solid var(--panel-border);border-radius:14px;color:var(--muted)}
@media(max-width:700px){.shell{padding:22px 15px 34px}.topbar{margin-bottom:29px}.topbar-actions{gap:8px}.theme-toggle{padding:7px 9px}.heading{display:block}.periods{width:max-content;margin-top:20px;max-width:100%}.periods button{padding:9px 11px}.cards{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.card{padding:17px 15px;min-height:118px}.card-value{font-size:30px}.panel{padding:17px 14px 12px}.graph{height:220px}.footer{display:block;line-height:1.8}}
@media(max-width:390px){.theme-toggle{padding:7px}.theme-toggle #themeToggleLabel{display:none}.periods{gap:0}.periods button{padding:8px 9px;font-size:12px}.card-foot{font-size:11px}}
</style>
</head>
<body>
<main class="shell">
  <header class="topbar">
    <div class="brand">
      <span class="brand-mark"><img src="/static/icons/radio-station.png" alt=""></span>
      <span>SKY WEATHER OUTPOST</span>
    </div>
    <div class="topbar-actions">
      <button id="themeToggle" class="theme-toggle" type="button" aria-pressed="false" aria-label="Przełącz na ciemny motyw">
        <span id="themeToggleIcon" aria-hidden="true">☾</span>
        <span id="themeToggleLabel">Ciemny motyw</span>
      </button>
      <div class="live"><span class="pulse"></span><span>lokalne pomiary</span></div>
    </div>
  </header>

  <nav class="view-tabs" aria-label="Widoki dashboardu">
    <button id="weatherTab" type="button" aria-pressed="true">Pogoda</button>
    <button id="homeTab" type="button" aria-pressed="false" hidden>Dom</button>
  </nav>

  <div id="weatherView">
  <section class="heading">
    <div>
      <p class="eyebrow" id="siteLabel">Stacja pogodowa</p>
      <h1>Historia pogody</h1>
      <p class="subtitle"><span id="nodeLabel">Węzeł</span> · <span id="rangeLabel">Temperatura i wilgotność w czasie</span></p>
      <label id="sensorPicker" class="sensor-picker" hidden for="sensorSelect">Czujnik<select id="sensorSelect" aria-label="Wybierz czujnik pogodowy"></select></label>
    </div>
    <nav class="periods" aria-label="Zakres historii">
      <button type="button" data-period="day" aria-pressed="true">Dzień</button>
      <button type="button" data-period="week" aria-pressed="false">Tydzień</button>
      <button type="button" data-period="month" aria-pressed="false">Miesiąc</button>
      <button type="button" data-period="year" aria-pressed="false">Rok</button>
    </nav>
  </section>

  <div class="notice" id="notice" role="status"></div>

  <section class="cards" aria-label="Najnowszy odczyt">
    <article class="card">
      <div class="card-label">Temperatura</div>
      <div class="card-value" id="temperatureNow">—<small>°C</small></div>
      <div class="card-foot" id="temperatureAt">Oczekiwanie na dane</div>
    </article>
    <article class="card humidity">
      <div class="card-label">Wilgotność</div>
      <div class="card-value" id="humidityNow">—<small>%</small></div>
      <div class="card-foot" id="humidityAt">Oczekiwanie na dane</div>
    </article>
    <article class="card dewpoint">
      <div class="card-label">Punkt rosy</div>
      <div class="card-value" id="dewPointNow">—<small>°C</small></div>
      <div class="card-foot" id="dewPointAt">Wyliczany z temperatury i wilgotności</div>
    </article>
  </section>

  <section class="panel">
    <div class="panel-head">
      <h2 class="panel-title">Temperatura</h2>
      <span class="legend"><i></i> średnia <span>·</span> zakres min–max</span>
    </div>
    <div class="graph" id="temperatureChart" aria-label="Wykres temperatury"></div>
  </section>

  <section class="panel">
    <div class="panel-head">
      <h2 class="panel-title">Wilgotność</h2>
      <span class="legend"><i style="background:var(--blue)"></i> średnia <span>·</span> zakres min–max</span>
    </div>
    <div class="graph" id="humidityChart" aria-label="Wykres wilgotności"></div>
  </section>

  <section class="panel" id="transitPanel" aria-labelledby="transitTitle" hidden>
    <div class="panel-head">
      <h2 class="panel-title" id="transitTitle">Ulubione odjazdy</h2>
      <span class="legend" id="transitUpdatedAt"></span>
    </div>
    <div class="transit-board" id="transitBoard" aria-live="polite"></div>
  </section>
  </div>

  <section id="homeView" hidden>
    <div class="heading home-heading">
      <div>
        <p class="eyebrow">Domowy węzeł</p>
        <h1>Dom</h1>
        <p class="subtitle">Zigbee · temperatura, jakość powietrza i rośliny</p>
      </div>
    </div>
    <p class="home-status" id="homeStatus" role="status">Pobieranie odczytów…</p>
    <div class="home-grid" id="homeDevices" aria-live="polite"></div>
    <section class="panel" id="homeAirHistoryPanel" aria-labelledby="homeAirHistoryTitle" hidden>
      <div class="panel-head home-history-toolbar">
        <div>
          <h2 class="panel-title" id="homeAirHistoryTitle">Jakość powietrza · historia</h2>
          <p>Średnia w przedziale · zakres min–max</p>
        </div>
        <div class="periods" aria-label="Zakres historii jakości powietrza">
          <button type="button" data-home-period="day" aria-pressed="true">Dzień</button>
          <button type="button" data-home-period="week" aria-pressed="false">Tydzień</button>
          <button type="button" data-home-period="month" aria-pressed="false">Miesiąc</button>
          <button type="button" data-home-period="year" aria-pressed="false">Rok</button>
        </div>
      </div>
      <div class="home-air-devices" id="homeAirDevices"></div>
    </section>
    <p class="home-note">Interpretacje są orientacyjne. Czujniki domowe mogą wymagać porównania z pomiarem referencyjnym.</p>
  </section>

  <footer class="footer" id="weatherFooter">
    <span id="sensorLabel">Czujnik —</span>
    <span id="batteryStatus" class="battery-unknown">Bateria: —</span>
    <span id="dataStatus">Ostatni pomiar: —</span>
    <span>Ostatnia aktualizacja: <strong id="updatedAt">—</strong></span>
    <span>Ikona: <a href="https://www.flaticon.com/free-icon/radio-station_4345688?related_id=4345687&amp;origin=search" target="_blank" rel="noopener noreferrer">Radio station — Magnific / Flaticon</a></span>
  </footer>
  <footer class="footer" id="homeFooter" hidden>
    <span id="homeUpdatedAt">Ostatnia aktualizacja: —</span>
    <span>Odczyty lokalne · Zigbee2MQTT</span>
  </footer>
</main>
<script>
(() => {
  const periodLabels = {day:"ostatnie 24 godziny",week:"ostatnie 7 dni",month:"ostatnie 30 dni",year:"ostatnie 365 dni"};
  let period = "day";
  let timezone = "Europe/Warsaw";
  let currentData = null;
  let historyData = null;
  let selectedDeviceKey = null;
  let resizeTimer;
  let transitRequestFailed = false;
  let transitTimer = null;
  let transitIntervalSeconds = 20;
  let homeTimer = null;
  let homeHistoryTimer = null;
  let homeHistoryPeriod = "day";
  let homeHistoryData = null;

  const $ = (id) => document.getElementById(id);
  const number = (value) => new Intl.NumberFormat("pl-PL", {maximumFractionDigits:1}).format(value);
  const dateTime = (value, options) => new Intl.DateTimeFormat("pl-PL", {timeZone:timezone,...options}).format(new Date(value));

  function readSavedTheme() {
    try {
      const savedTheme = localStorage.getItem("swo-theme");
      return savedTheme === "dark" || savedTheme === "light" ? savedTheme : null;
    } catch (_error) {
      return null;
    }
  }

  function setTheme(theme, persist = false) {
    document.documentElement.dataset.theme = theme;
    const isDark = theme === "dark";
    $("themeToggle").setAttribute("aria-pressed", String(isDark));
    $("themeToggle").setAttribute(
      "aria-label",
      isDark ? "Przełącz na jasny motyw" : "Przełącz na ciemny motyw"
    );
    $("themeToggleIcon").textContent = isDark ? "☀" : "☾";
    $("themeToggleLabel").textContent = isDark ? "Jasny motyw" : "Ciemny motyw";
    if (persist) {
      try {
        localStorage.setItem("swo-theme", theme);
      } catch (_error) {
        // Keep the selected theme for this page even if storage is unavailable.
      }
    }
  }

  const themePreference = window.matchMedia("(prefers-color-scheme: dark)");
  $("themeToggle").addEventListener("click", () => {
    const nextTheme = document.documentElement.dataset.theme === "dark"
      ? "light"
      : "dark";
    setTheme(nextTheme, true);
  });
  themePreference.addEventListener("change", (event) => {
    if (!readSavedTheme()) setTheme(event.matches ? "dark" : "light");
  });
  setTheme(document.documentElement.dataset.theme || "light");

  document.querySelectorAll("[data-period]").forEach((button) => {
    button.addEventListener("click", () => {
      period = button.dataset.period;
      document.querySelectorAll("[data-period]").forEach((item) => item.setAttribute("aria-pressed", String(item === button)));
      load();
    });
  });

  function updateSensorSelector(devices) {
    const picker=$("sensorPicker");
    const select=$("sensorSelect");
    const selected=devices.some((device)=>device.key===selectedDeviceKey);
    if(!selected) selectedDeviceKey=devices.length?devices[0].key:null;
    picker.hidden=devices.length<2;
    select.replaceChildren();
    devices.forEach((device)=>{
      const option=document.createElement("option");
      option.value=device.key;
      option.textContent=device.name;
      select.appendChild(option);
    });
    if(selectedDeviceKey) select.value=selectedDeviceKey;
  }

  function latestWeather(device, configuredDevice) {
    if (!configuredDevice) {
      $("temperatureNow").innerHTML = "—<small>°C</small>";
      $("humidityNow").innerHTML = "—<small>%</small>";
      $("dewPointNow").innerHTML = "—<small>°C</small>";
      $("temperatureAt").textContent = "Brak odebranego odczytu";
      $("humidityAt").textContent = "Brak odebranego odczytu";
      $("dewPointAt").textContent = "Brak danych do obliczenia";
      $("sensorLabel").textContent = "Brak skonfigurowanego czujnika";
      setBatteryStatus(null);
      return;
    }
    if (!device) {
      $("temperatureNow").innerHTML = "—<small>°C</small>";
      $("humidityNow").innerHTML = "—<small>%</small>";
      $("dewPointNow").innerHTML = "—<small>°C</small>";
      $("temperatureAt").textContent = "Brak odebranego odczytu";
      $("humidityAt").textContent = "Brak odebranego odczytu";
      $("dewPointAt").textContent = "Brak danych do obliczenia";
      $("sensorLabel").textContent = "Czujnik: " + configuredDevice.name;
      setBatteryStatus(null);
      return;
    }
    const isInvalid = device.quality && device.quality.status === "invalid";
    const measurements = isInvalid ? {} : (device.measurements || {});
    const at = device.measured_at || device.received_at;
    const when = at ? dateTime(at,{hour:"2-digit",minute:"2-digit",day:"2-digit",month:"2-digit"}) : "—";
    const temperature = measurements.temperature;
    const humidity = measurements.humidity;
    $("temperatureNow").innerHTML = temperature ? number(temperature.value) + "<small>°C</small>" : "—";
    $("humidityNow").innerHTML = humidity ? number(humidity.value) + "<small>%</small>" : "—";
    const dewPoint = device.derived && device.derived.dew_point;
    $("dewPointNow").innerHTML = dewPoint
      ? number(dewPoint.value) + "<small>°C</small>"
      : "—<small>°C</small>";
    $("dewPointAt").textContent = dewPoint
      ? "Wyliczany z temperatury i wilgotności"
      : "Brak danych do obliczenia";
    $("temperatureAt").textContent = "Pomiar: " + when;
    $("humidityAt").textContent = "Pomiar: " + when;
    $("sensorLabel").textContent = "Czujnik: " + device.name;
    setBatteryStatus(measurements.battery_ok);
  }

  function setBatteryStatus(battery) {
    const status=$("batteryStatus");
    status.classList.remove("battery-ok","battery-low","battery-unknown");
    if(!battery||!Number.isFinite(Number(battery.value))){
      status.textContent="Bateria: brak danych";
      status.classList.add("battery-unknown");
      return;
    }
    const isOk=Number(battery.value)===1;
    status.textContent=isOk?"Bateria: OK":"Bateria: niska";
    status.classList.add(isOk?"battery-ok":"battery-low");
  }

  function updateDataStatus(device, historyDevice, history) {
    const status=$("dataStatus");
    const latest=device&&(device.measured_at||device.received_at);
    if(!latest){
      status.textContent="Ostatni pomiar: brak";
      return;
    }
    const latestTime=Date.parse(latest);
    const reportedAge=device.quality&&device.quality.age_seconds;
    const age=reportedAge!==null&&Number.isFinite(Number(reportedAge))
      ? Math.max(0,Number(reportedAge))*1000
      : Math.max(0,Date.now()-latestTime);
    const ageLabel=age<60000?"przed chwilą":age<3600000?Math.floor(age/60000)+" min temu":age<86400000?Math.floor(age/3600000)+" godz. temu":Math.floor(age/86400000)+" dni temu";
    const latestLabel=dateTime(latest,{hour:"2-digit",minute:"2-digit",day:"2-digit",month:"2-digit"});
    const points=(historyDevice&&historyDevice.points||[]).map((point)=>Date.parse(point.at)).filter(Number.isFinite).sort((a,b)=>a-b);
    const bucketMilliseconds=(Number(history.bucket_seconds)||0)*1000;
    let missingBuckets=0;
    if(bucketMilliseconds>0){
      for(let index=1;index<points.length;index++){
        const bucketGap=(points[index]-points[index-1])/bucketMilliseconds;
        if(bucketGap>1.5) missingBuckets+=Math.max(1,Math.round(bucketGap)-1);
      }
    }
    const bucketSeconds=Number(history.bucket_seconds)||0;
    const bucketLabel=bucketSeconds>=3600?bucketSeconds/3600+" h":bucketSeconds/60+" min";
    const coverageLabel=points.length
      ? "Puste przedziały (krok "+bucketLabel+"): "+missingBuckets
      : "Brak pomiarów w tym okresie";
    const qualityFlags=device.quality&&Array.isArray(device.quality.flags)?device.quality.flags:[];
    const qualityLabels={stale:"nieaktualne",suspect:"podejrzane",invalid:"niepoprawne"};
    const qualityLabel=qualityFlags.length
      ? qualityFlags.map((flag)=>qualityLabels[flag]||flag).join(", ")
      : "OK";
    status.textContent="Ostatni pomiar: "+latestLabel+" ("+ageLabel+") · "+coverageLabel+" · Jakość: "+qualityLabel;
  }

  function chart(container, points, metric, unit, bucketSeconds, options = {}) {
    const chartPeriod = options.period || period;
    const historyRange = options.range || historyData || {};
    const metricLabel = options.metricLabel || (metric === "temperature" ? "Temperatura" : "Wilgotność");
    const usable = points.map((point) => {
      const item = point.measurements && point.measurements[metric];
      return item ? {at:point.at,timestamp:Date.parse(point.at),average:Number(item.average),min:Number(item.min),max:Number(item.max),samples:item.samples} : null;
    }).filter(Boolean);
    if (!usable.length) {
      container.innerHTML = '<div class="empty">Brak pomiarów w tym zakresie</div>';
      return;
    }

    const width = Math.max(320, Math.round(container.clientWidth || 800));
    const height = Math.max(200, Math.round(container.clientHeight || 250));
    const left=54,right=16,top=14,bottom=34,plotW=width-left-right,plotH=height-top-bottom;
    let low=Math.min(...usable.map((item)=>item.min));
    let high=Math.max(...usable.map((item)=>item.max));
    const niceStep=(raw)=>{
      const magnitude=Math.pow(10,Math.floor(Math.log10(raw)));
      const fraction=raw/magnitude;
      const nice=fraction<=1.5?1:fraction<=2.25?2:fraction<=3.75?2.5:fraction<=7.5?5:10;
      return nice*magnitude;
    };
    const yTicks=[];
    if(metric==="temperature"){
      const extent=Math.max(Math.abs(low),Math.abs(high),0.5);
      const step=niceStep(extent/3);
      const segments=Math.ceil(extent/step);
      low=-segments*step; high=segments*step;
      for(let index=-segments;index<=segments;index++) yTicks.push(Number((index*step).toFixed(2)));
    }else{
      if(low===high){low-=1;high+=1;}
      const step=niceStep((high-low)/6);
      low=Math.floor(low/step)*step; high=Math.ceil(high/step)*step;
      for(let value=low;value<=high+step*0.001;value+=step) yTicks.push(Number(value.toFixed(2)));
    }
    const requestedStart=Date.parse(historyRange.from||"");
    const requestedEnd=Date.parse(historyRange.to||"");
    const firstTimestamp=Number.isFinite(requestedStart)?requestedStart:Date.parse(usable[0].at);
    const lastTimestamp=Number.isFinite(requestedEnd)?requestedEnd:Date.parse(usable[usable.length-1].at);
    const xAt=(timestamp)=>left+(lastTimestamp===firstTimestamp?plotW/2:(timestamp-firstTimestamp)*plotW/(lastTimestamp-firstTimestamp));
    const x=(index)=>xAt(usable[index].timestamp);
    const y=(value)=>top+(high-value)*plotH/(high-low);
    const boundaryXs=[];
    const monthBoundaries=[];
    const calendarFormatter=new Intl.DateTimeFormat("en-GB",{timeZone:timezone,year:"numeric",month:"2-digit",day:"2-digit",weekday:"short",hour:"2-digit",minute:"2-digit",hourCycle:"h23"});
    for(let timestamp=Math.ceil(firstTimestamp/3600000)*3600000;timestamp<=lastTimestamp;timestamp+=3600000){
      const parts=Object.fromEntries(calendarFormatter.formatToParts(new Date(timestamp)).map((part)=>[part.type,part.value]));
      if(parts.hour!=="00"||parts.minute!=="00") continue;
      const isMonthStart=parts.day==="01";
      const isBoundary=chartPeriod==="day"
        ||(chartPeriod==="week"&&parts.weekday==="Mon")
        ||(chartPeriod==="month"&&isMonthStart)
        ||(chartPeriod==="year"&&isMonthStart&&parts.month==="01");
      if(isBoundary) boundaryXs.push(xAt(timestamp));
      if(chartPeriod==="year"&&isMonthStart) monthBoundaries.push(timestamp);
    }

    const ns="http://www.w3.org/2000/svg";
    const svg=document.createElementNS(ns,"svg");
    svg.setAttribute("viewBox","0 0 "+width+" "+height);
    svg.setAttribute("role","img");
    svg.setAttribute("aria-label",metricLabel+" w okresie "+periodLabels[chartPeriod]);

    function element(tag,attrs,text) {
      const node=document.createElementNS(ns,tag);
      Object.entries(attrs||{}).forEach(([key,value])=>node.setAttribute(key,String(value)));
      if(text!==undefined) node.textContent=text;
      svg.appendChild(node);
      return node;
    }
    yTicks.forEach((value)=>{
      const yy=y(value);
      element("line",{x1:left,y1:yy,x2:width-right,y2:yy,class:"gridline"});
      element("text",{x:left-9,y:yy+4,"text-anchor":"end",class:"axis-label"},number(value)+unit);
    });
    const maxGapMilliseconds=options.connectGaps
      ? Infinity
      : Math.max(1,Number(bucketSeconds)||0)*1500;
    const segments=[];
    usable.forEach((item,index)=>{
      const previous=usable[index-1];
      if(!previous||item.timestamp-previous.timestamp>maxGapMilliseconds) segments.push([]);
      segments[segments.length-1].push({item,index});
    });
    segments.forEach((segment)=>{
      if(segment.length===1){
        const {item,index}=segment[0];
        if(item.max>item.min) element("line",{x1:x(index),y1:y(item.max),x2:x(index),y2:y(item.min),class:"range-bar"});
        return;
      }
      const upper=segment.map(({item,index})=>x(index)+","+y(item.max));
      const lower=segment.map(({item,index})=>x(index)+","+y(item.min)).reverse();
      element("polygon",{points:upper.concat(lower).join(" "),class:"range"});
    });
    boundaryXs.forEach((xx)=>element("line",{x1:xx,y1:top,x2:xx,y2:top+plotH,class:"midnight-line"}));
    if(metric==="temperature"){
      element("line",{x1:left,y1:y(0),x2:width-right,y2:y(0),class:"zero-line"});
    }
    segments.forEach((segment)=>{
      const line=segment.map(({item,index},segmentIndex)=>(segmentIndex?"L":"M")+" "+x(index)+" "+y(item.average)).join(" ");
      element("path",{d:line,class:"line",stroke:metric==="humidity"?"var(--blue)":"var(--green)"});
    });
    let timeLabels;
    if(chartPeriod==="day"){
      const hourFormatter=new Intl.DateTimeFormat("en-GB",{timeZone:timezone,hour:"2-digit",minute:"2-digit",hourCycle:"h23"});
      const fullHourLabels=[];
      for(let timestamp=Math.ceil(firstTimestamp/3600000)*3600000;timestamp<=lastTimestamp;timestamp+=3600000){
        const parts=hourFormatter.formatToParts(new Date(timestamp));
        const hour=Number(parts.find((part)=>part.type==="hour").value);
        const minute=parts.find((part)=>part.type==="minute").value;
        if(minute==="00"&&hour%2===0){
          const label=hourFormatter.format(new Date(timestamp)).replace(":",".");
          fullHourLabels.push({x:xAt(timestamp),label});
        }
      }
      const maxLabels=Math.max(3,Math.floor(plotW/54)+1);
      const stride=Math.max(1,Math.ceil(fullHourLabels.length/maxLabels));
      timeLabels=fullHourLabels.filter((_,index)=>index%stride===0);
    }else if(chartPeriod==="year"){
      const monthFormatter=new Intl.DateTimeFormat("pl-PL",{timeZone:timezone,month:"short",year:"2-digit"});
      const monthTicks=[firstTimestamp,...monthBoundaries.filter((timestamp)=>timestamp>firstTimestamp+60000)];
      const monthStride=Math.max(1,Math.ceil(monthTicks.length*40/plotW));
      timeLabels=monthTicks.filter((_,index)=>index===0||index%monthStride===0).map((timestamp)=>({
        x:xAt(timestamp),
        label:monthFormatter.format(new Date(timestamp)).replace(".","")
      }));
    }else{
      const labelCount=Math.min(8,Math.max(3,Math.floor(plotW/120)+1));
      const labelStyle=chartPeriod==="week"?{weekday:"short",hour:"2-digit"}:{day:"2-digit",month:"2-digit"};
      timeLabels=Array.from({length:labelCount},(_,index)=>{
        const timestamp=firstTimestamp+(lastTimestamp-firstTimestamp)*index/(labelCount-1);
        return {x:xAt(timestamp),label:dateTime(timestamp,labelStyle)};
      });
    }
    timeLabels.forEach((item,index)=>{
      const anchor=index===0?"start":index===timeLabels.length-1?"end":"middle";
      element("text",{x:item.x,y:height-8,"text-anchor":anchor,class:"axis-label"},item.label);
    });
    const tooltip=document.createElement("div");
    tooltip.className="chart-tooltip";
    tooltip.id=(options.idPrefix||"")+metric+"-tooltip";
    tooltip.setAttribute("role","tooltip");
    tooltip.hidden=true;

    function showTooltip(item,pointX,pointY) {
      tooltip.replaceChildren();
      const heading=document.createElement("strong");
      heading.textContent=dateTime(item.at,{weekday:"short",day:"numeric",month:"long",hour:"2-digit",minute:"2-digit"});
      const average=document.createElement("div");
      average.textContent="Średnia: "+number(item.average)+" "+unit;
      const range=document.createElement("div");
      range.textContent="Zakres: "+number(item.min)+"–"+number(item.max)+" "+unit;
      const samples=document.createElement("div");
      samples.textContent="Próbek: "+item.samples;
      tooltip.append(heading,average,range,samples);
      tooltip.hidden=false;

      const rect=container.getBoundingClientRect();
      const xInContainer=pointX/width*rect.width;
      const yInContainer=pointY/height*rect.height;
      const halfTooltip=tooltip.offsetWidth/2;
      tooltip.style.left=Math.max(halfTooltip+8,Math.min(rect.width-halfTooltip-8,xInContainer))+"px";
      const below=yInContainer<68;
      tooltip.style.top=(below?yInContainer+12:yInContainer-10)+"px";
      tooltip.style.transform=below?"translate(-50%,0)":"translate(-50%,-100%)";
    }

    function hideTooltip() {
      tooltip.hidden=true;
    }

    const markerStride=Math.max(1,Math.ceil(usable.length/Math.max(8,Math.floor(plotW/24))));
    const markerIndexes=new Set();
    for(let index=0;index<usable.length;index+=markerStride) markerIndexes.add(index);
    markerIndexes.add(usable.length-1);
    markerIndexes.forEach((index)=>{
      const item=usable[index];
      const dot=element("circle",{
        cx:x(index),
        cy:y(item.average),
        r:3.4,
        class:"dot",
        stroke:metric==="humidity"?"var(--blue)":"var(--green)",
        tabindex:"0",
        "aria-describedby":tooltip.id,
        "aria-label":dateTime(item.at,{day:"numeric",month:"long",hour:"2-digit",minute:"2-digit"})+
          ": "+number(item.average)+" "+unit+", min "+number(item.min)+", max "+number(item.max)
      });
      dot.addEventListener("focus",()=>showTooltip(item,x(index),y(item.average)));
      dot.addEventListener("blur",hideTooltip);
      dot.appendChild(document.createElementNS(ns,"title")).textContent=
        dateTime(item.at,{day:"numeric",month:"long",hour:"2-digit",minute:"2-digit"})+
        ": "+number(item.average)+" "+unit+" (min "+number(item.min)+", max "+number(item.max)+", n="+item.samples+")";
    });

    svg.addEventListener("pointermove",(event)=>{
      if(event.pointerType==="touch") return;
      const rect=svg.getBoundingClientRect();
      const px=(event.clientX-rect.left)*width/rect.width;
      const py=(event.clientY-rect.top)*height/rect.height;
      if(px<left||px>width-right||py<top||py>top+plotH){
        hideTooltip();
        return;
      }
      let nearestIndex=null;
      let nearestDistance=Infinity;
      markerIndexes.forEach((index)=>{
        const dx=(x(index)-px)*rect.width/width;
        const dy=(y(usable[index].average)-py)*rect.height/height;
        const candidateDistance=dx*dx+dy*dy;
        if(candidateDistance<nearestDistance){
          nearestIndex=index;
          nearestDistance=candidateDistance;
        }
      });
      if(nearestIndex===null||nearestDistance>14*14){
        hideTooltip();
        return;
      }
      showTooltip(usable[nearestIndex],x(nearestIndex),y(usable[nearestIndex].average));
    });
    svg.addEventListener("pointerleave",hideTooltip);
    container.replaceChildren(svg,tooltip);
  }

  function render() {
    const current=currentData || {};
    const history=historyData || {};
    timezone=(current.site && current.site.timezone)||(history.site && history.site.timezone)||timezone;
    $("siteLabel").textContent=(current.site && current.site.name)||(history.site && history.site.name)||"Stacja pogodowa";
    $("nodeLabel").textContent=(current.node && current.node.name)||(history.node && history.node.name)||$("siteLabel").textContent;
    $("rangeLabel").textContent=periodLabels[period]+" · agregaty temperatury i wilgotności";
    const weatherDevices=(history.devices||[]).filter((item)=>item.type==="weather_sensor");
    updateSensorSelector(weatherDevices);
    const weather=weatherDevices.find((item)=>item.key===selectedDeviceKey)||null;
    const currentWeather=(current.devices||[]).find((item)=>item.key===selectedDeviceKey)||null;
    const points=weather?weather.points||[]:[];
    latestWeather(currentWeather,weather);
    updateDataStatus(currentWeather,weather,history);
    chart($("temperatureChart"),points,"temperature","°C",history.bucket_seconds);
    chart($("humidityChart"),points,"humidity","%",history.bucket_seconds);
    $("updatedAt").textContent=dateTime(new Date().toISOString(),{hour:"2-digit",minute:"2-digit",second:"2-digit"});
  }

  async function load() {
    const notice=$("notice");
    notice.style.display="none";
    try {
      const [currentResponse,historyResponse]=await Promise.all([
        fetch("/api/v1/public/current",{cache:"no-store"}),
        fetch("/api/v1/public/history?period="+encodeURIComponent(period),{cache:"no-store"})
      ]);
      if(!currentResponse.ok||!historyResponse.ok) throw new Error("Serwer zwrócił błąd podczas pobierania danych.");
      [currentData,historyData]=await Promise.all([currentResponse.json(),historyResponse.json()]);
      render();
    } catch(error) {
      notice.textContent="Nie udało się pobrać danych: "+error.message;
      notice.style.display="block";
    }
  }

  function renderTransit(payload) {
    const panel=$("transitPanel");
    const board=$("transitBoard");
    const favorites=payload&&Array.isArray(payload.favorites)?payload.favorites:[];
    if(!payload||!payload.enabled||!favorites.length){
      panel.hidden=true;
      return;
    }
    panel.hidden=false;
    board.replaceChildren();
    transitIntervalSeconds=Math.max(5,Number(payload.refresh_seconds)||20);
    const loading=favorites.some((favorite)=>favorite.status==="loading");
    if(transitTimer) window.clearInterval(transitTimer);
    transitTimer=window.setInterval(loadTransit,(loading?3:transitIntervalSeconds)*1000);
    const liveTimestamp=payload.realtime_updated_at?Date.parse(payload.realtime_updated_at):NaN;
    const liveAge=Number.isFinite(liveTimestamp)?Math.max(0,Date.now()-liveTimestamp):null;
    const liveLabel=loading
      ? "pobieranie odjazdów…"
      : liveAge===null
      ? "brak danych live · rozkład awaryjny"
      : liveAge>120000
        ? "dane live nieaktualne · rozkład awaryjny"
        : "dane live ZTP: "+dateTime(payload.realtime_updated_at,{hour:"2-digit",minute:"2-digit",second:"2-digit"});
    $("transitUpdatedAt").textContent=liveLabel;
    favorites.forEach((favorite)=>{
      const card=document.createElement("article");
      card.className="transit-favorite";
      const heading=document.createElement("h3");
      heading.className="transit-favorite-title";
      const routeNumber=String(favorite.route_short_name||"");
      const displayName=favorite.name||[favorite.stop_name,favorite.direction].filter(Boolean).join(" → ");
      if(routeNumber){
        const line=document.createElement("span");
        line.className="transit-line-number";
        line.textContent=routeNumber;
        const routeName=document.createElement("span");
        routeName.textContent=displayName.startsWith(routeNumber)
          ? displayName.slice(routeNumber.length).replace(/^\s*[—–-]\s*/,"")
          : displayName;
        heading.append(line,routeName);
      }else{
        heading.textContent=displayName;
      }
      card.appendChild(heading);
      if(favorite.status!=="ok"||!Array.isArray(favorite.departures)||!favorite.departures.length){
        const message=document.createElement("div");
        message.className="transit-message";
        message.textContent=favorite.message||"Brak dostępnych odjazdów";
        card.appendChild(message);
      }else{
        const now=Date.now();
        const nextDepartureIndex=favorite.departures.findIndex((departure)=>Date.parse(departure.predicted_at)>now);
        const leaveEarlyMinutes=Number(favorite.leave_early_minutes);
        const leaveReminderWindowMinutes=Number(favorite.leave_reminder_window_minutes);
        const leaveReminderCutoffMinutes=Number(favorite.leave_reminder_cutoff_minutes);
        const leaveLuckWindowMinutes=Number(favorite.leave_luck_window_minutes);
        favorite.departures.forEach((departure,index)=>{
          const row=document.createElement("div");
          row.className="transit-departure";
          const time=document.createElement("div");
          time.className="transit-time";
          time.textContent=dateTime(departure.predicted_at,{hour:"2-digit",minute:"2-digit"});
          const detail=document.createElement("div");
          detail.className="transit-detail";
          const minutes=Number(departure.minutes);
          const eta=Number.isFinite(minutes)?(minutes===0?"teraz":"za "+minutes+" min"):"";
          const sourceLabels={vehicle_position:"GPS + rozkład",trip_update:"predykcja live",schedule:"rozkład"};
          const source=document.createElement("span");
          source.className="transit-source";
          source.textContent=sourceLabels[departure.source]||departure.source||"";
          const scheduled=document.createElement("span");
          scheduled.textContent=" · rozkład "+dateTime(departure.scheduled_at,{hour:"2-digit",minute:"2-digit"});
          const delay=Number(departure.delay_seconds)||0;
          const delayText=document.createElement("span");
          if(delay>=60){
            delayText.className="transit-delay";
            delayText.textContent=" · opóźnienie "+Math.floor(delay/60)+" min";
          }else if(delay<=-60){
            delayText.className="transit-delay";
            delayText.textContent=" · przed czasem "+Math.floor(Math.abs(delay)/60)+" min";
          }
          detail.append(eta?document.createTextNode(eta+" · "):document.createTextNode(""),source,scheduled,delayText);
          const departureTimestamp=Date.parse(departure.predicted_at);
          const minutesUntilDeparture=(departureTimestamp-now)/60000;
          if(index===nextDepartureIndex&&Number.isFinite(leaveEarlyMinutes)&&Number.isFinite(leaveReminderWindowMinutes)&&Number.isFinite(leaveReminderCutoffMinutes)&&Number.isFinite(leaveLuckWindowMinutes)&&minutesUntilDeparture>0&&minutesUntilDeparture<=leaveEarlyMinutes+leaveReminderWindowMinutes&&(minutesUntilDeparture<=leaveReminderCutoffMinutes+leaveLuckWindowMinutes||minutesUntilDeparture>=leaveEarlyMinutes)){
            const leaveHint=document.createElement("span");
            if(minutesUntilDeparture<=leaveReminderCutoffMinutes){
              leaveHint.className="transit-leave-hint transit-leave-hint--urgent";
              leaveHint.textContent="Ucieknie";
            }else if(minutesUntilDeparture<=leaveReminderCutoffMinutes+leaveLuckWindowMinutes){
              leaveHint.className="transit-leave-hint transit-leave-hint--luck";
              leaveHint.textContent="Test your luck";
            }else{
              leaveHint.className="transit-leave-hint";
              leaveHint.textContent="Dobry moment na wyjście";
            }
            detail.append(document.createElement("br"),leaveHint);
          }
          row.append(time,detail);
          card.appendChild(row);
        });
      }
      board.appendChild(card);
    });
  }

  async function loadTransit() {
    try{
      const response=await fetch("/api/v1/local/transit/departures",{cache:"no-store"});
      if(response.status===404){
        $("transitPanel").hidden=true;
        return;
      }
      if(!response.ok) throw new Error("Serwer nie zwrócił danych o odjazdach");
      renderTransit(await response.json());
      transitRequestFailed=false;
    }catch(_error){
      if(transitRequestFailed) return;
      transitRequestFailed=true;
      const panel=$("transitPanel");
      panel.hidden=false;
      $("transitUpdatedAt").textContent="";
      const message=document.createElement("div");
      message.className="transit-message";
      message.textContent="Nie można teraz pobrać danych o odjazdach.";
      $("transitBoard").replaceChildren(message);
    }
  }

  const homeMetricLabels = {
    temperature: ["Temperatura", "°C"], humidity: ["Wilgotność powietrza", "%"],
    battery: ["Bateria", "%"], battery_ok: ["Bateria", ""], linkquality: ["Sygnał Zigbee", "lqi"],
    co2: ["CO₂", "ppm"], voc: ["VOC", "ppb"], formaldehyde: ["Formaldehyd", "µg/m³"],
    soil_moisture: ["Wilgotność gleby", "%"], soil_dry: ["Suchość podłoża", ""],
    soil_fertility: ["Żyzność gleby", "indeks"], nitrogen: ["Azot", "mg/kg"],
    phosphorus: ["Fosfor", "mg/kg"], potassium: ["Potas", "mg/kg"], illuminance: ["Oświetlenie", "lx"]
  };

  const homeGaugeScales = {
    humidity: {min:0,max:100,ticks:[[0,"0 %"],[30,"30"],[60,"60"],[100,"100 %"]],bands:[[30,"high"],[60,"good"],[100,"caution"]]},
    co2: {min:400,max:3000,ticks:[[400,"400 ppm"],[1000,"1000"],[2000,"2000"],[3000,"3000 ppm"]],bands:[[800,"good"],[1200,"caution"],[2000,"high"],[3000,"critical"]]},
    voc: {min:0,max:2000,ticks:[[0,"0 ppb"],[500,"500"],[1000,"1000"],[2000,"2000 ppb"]],bands:[[2000,"neutral"]]},
    formaldehyde: {min:0,max:200,ticks:[[0,"0 µg/m³"],[50,"50"],[100,"100"],[200,"200 µg/m³"]],bands:[[100,"good"],[200,"high"]]},
    soil_moisture: {min:0,max:100,ticks:[[0,"0 %"],[50,"50"],[100,"100 %"]],bands:[[100,"soil"]]}
  };

  function createHomeGauge(metric, raw, label) {
    const scale = homeGaugeScales[metric];
    if (!scale) return null;
    const percentFor = (value) => Math.max(0, Math.min(100, ((value - scale.min) / (scale.max - scale.min)) * 100));
    const gauge = document.createElement("div");
    gauge.className = "home-gauge";
    gauge.setAttribute("role", "meter");
    gauge.setAttribute("aria-label", label);
    gauge.setAttribute("aria-valuemin", String(scale.min));
    gauge.setAttribute("aria-valuemax", String(scale.max));
    gauge.setAttribute("aria-valuenow", String(Math.max(scale.min, Math.min(scale.max, raw))));
    gauge.setAttribute("aria-valuetext", number(raw) + " " + (homeMetricLabels[metric][1] || ""));
    const track = document.createElement("div");
    track.className = "home-gauge-track";
    track.style.setProperty("--gauge-marker", percentFor(raw) + "%");
    let previous = scale.min;
    scale.bands.forEach(([end, tone]) => {
      const segment = document.createElement("span");
      segment.className = "home-gauge-band home-gauge-band--" + tone;
      segment.style.width = (percentFor(end) - percentFor(previous)) + "%";
      track.appendChild(segment);
      previous = end;
    });
    const marker = document.createElement("span");
    marker.className = "home-gauge-marker";
    track.appendChild(marker);
    const ticks = document.createElement("div");
    ticks.className = "home-gauge-scale";
    scale.ticks.forEach(([value, text]) => {
      const tick = document.createElement("span");
      tick.style.left = percentFor(value) + "%";
      tick.textContent = text;
      ticks.appendChild(tick);
    });
    gauge.append(track, ticks);
    return gauge;
  }

  const homeMetricTooltips = {
    voc: "VOC to zbiorcza grupa lotnych związków organicznych. W domu mogą je uwalniać m.in. farby i lakiery, środki czystości, kosmetyki, kleje, meble i materiały budowlane. Czujnik pokazuje wskaźnik orientacyjny, nie rozpoznaje konkretnych związków.",
    formaldehyde: "Formaldehyd (HCHO) może uwalniać się m.in. z płyt meblowych i materiałów budowlanych, a także z dymu tytoniowego. Odczyt czujnika jest orientacyjny; poziom odniesienia WHO 100 µg/m³ dotyczy średniej z 30 minut.",
    soil_moisture: "Dracena najlepiej rośnie w przepuszczalnym podłożu. Przed podlaniem pozwól przeschnąć jego wierzchnim 3–5 cm. Procent z tego czujnika jest orientacyjny — sprawdzaj też podłoże palcem."
  };

  function homeMetricSortRank(metric, device) {
    if (metric === "temperature") return 0;
    if (device.type === "air_quality_sensor" && metric === "humidity") return 1;
    if (homeGaugeScales[metric]) {
      return device.type === "air_quality_sensor" ? 2 : 1;
    }
    if (["battery", "battery_ok", "linkquality"].includes(metric)) return 4;
    return 3;
  }

  function homeComfortFor(device) {
    if (device.type !== "environment_sensor") return null;
    const measurements = device.measurements || {};
    const temperature = Number(measurements.temperature?.value);
    const humidity = Number(measurements.humidity?.value);
    if (!Number.isFinite(temperature) || !Number.isFinite(humidity)) return null;
    if (temperature >= 18 && temperature <= 25 && humidity >= 40 && humidity <= 60) {
      return {symbol:"(^‿^)", level:"good", label:"Komfort dobry"};
    }
    if (temperature < 16 || temperature > 27 || humidity < 30 || humidity > 60) {
      return {symbol:"(¬ _ ¬)", level:"poor", label:"Komfort słaby"};
    }
    return {symbol:"(・_・)", level:"neutral", label:"Komfort neutralny"};
  }

  function homeDeviceSubtitle(device) {
    if (device.type === "air_quality_sensor" && device.name === "Jakość powietrza") {
      return "(salon)";
    }
    return null;
  }

  function renderHome(payload) {
    const root = $("homeDevices");
    root.replaceChildren();
    const devices = Array.isArray(payload.devices) ? payload.devices : [];
    $("homeStatus").textContent = devices.length
      ? "Pomiary z lokalnych czujników Zigbee"
      : "Brak skonfigurowanych urządzeń Zigbee. Dodaj je w konfiguracji City Lab.";
    devices.forEach((device) => {
      const card = document.createElement("article");
      card.className = "home-card";
      const titleRow = document.createElement("div");
      titleRow.className = "home-card-title-row";
      const titleBlock = document.createElement("div");
      titleBlock.className = "home-card-title-block";
      const title = document.createElement("h2");
      const isDracaena = device.type === "plant_sensor" && String(device.name || "").toLowerCase().includes("dracena");
      title.textContent = isDracaena ? "Dracaena marginata" : device.name;
      if (isDracaena) title.classList.add("home-card-title--scientific");
      titleBlock.appendChild(title);
      const subtitleText = homeDeviceSubtitle(device);
      if (subtitleText) {
        const subtitle = document.createElement("span");
        subtitle.className = "home-card-subtitle";
        subtitle.textContent = subtitleText;
        titleBlock.appendChild(subtitle);
      }
      titleRow.appendChild(titleBlock);
      card.appendChild(titleRow);
      const stamp = device.measured_at || device.received_at;
      const cardStatus = document.createElement("p");
      cardStatus.className = "home-card-status";
      cardStatus.textContent = stamp ? "Ostatni odczyt: " + dateTime(stamp, {hour:"2-digit", minute:"2-digit", day:"2-digit", month:"2-digit"}) : "Oczekiwanie na pierwszy odczyt";
      card.appendChild(cardStatus);
      const measurements = device.measurements || {};
      Object.entries(measurements)
        .sort(([left], [right]) => homeMetricSortRank(left, device) - homeMetricSortRank(right, device))
        .forEach(([metric, measurement]) => {
        const definition = homeMetricLabels[metric];
        if (!definition || !Number.isFinite(Number(measurement.value))) return;
        const row = document.createElement("div");
        row.className = "home-metric";
        const label = document.createElement("span");
        label.className = "home-metric-label";
        label.textContent = definition[0];
        const tooltipText = metric === "soil_moisture" && device.type !== "plant_sensor"
          ? null
          : homeMetricTooltips[metric];
        if (tooltipText) {
          const info = document.createElement("button");
          const tooltipId = "home-tip-" + String(device.key || "sensor").replace(/[^a-zA-Z0-9_-]/g, "-") + "-" + metric;
          info.type = "button";
          info.className = "home-info-trigger";
          info.textContent = "i";
          info.setAttribute("aria-label", "Informacje o " + definition[0]);
          info.setAttribute("aria-describedby", tooltipId);
          const tooltip = document.createElement("span");
          tooltip.id = tooltipId;
          tooltip.className = "home-tooltip";
          tooltip.setAttribute("role", "tooltip");
          tooltip.textContent = tooltipText;
          label.append(info, tooltip);
        }
        const value = document.createElement("span");
        value.className = "home-metric-value";
        const raw = Number(measurement.value);
        value.textContent = metric === "battery_ok" || metric === "soil_dry"
          ? (raw >= 1 ? "Tak" : "Nie")
          : number(raw) + (definition[1] ? " " + definition[1] : "");
        row.append(label, value);
        const guidance = device.guidance && device.guidance[metric];
        const gauge = createHomeGauge(metric, raw, definition[0]);
        if (gauge) {
          if (guidance && guidance.level && guidance.level !== "ok") {
            value.classList.add("home-guidance--" + guidance.level);
          }
          row.appendChild(gauge);
        }
        if (guidance) {
          const note = document.createElement("span");
          note.className = "home-guidance home-guidance--" + (guidance.level || "neutral");
          note.textContent = guidance.label + (guidance.note ? " · " + guidance.note : "");
          if (device.type === "plant_sensor" && metric === "soil_moisture" && !(guidance.note)) {
            note.textContent += " · Dracena lubi lekko przeschnąć wierzch podłoża.";
          }
          row.appendChild(note);
        }
        card.appendChild(row);
      });
      const comfort = homeComfortFor(device);
      if (comfort) {
        const comfortRow = document.createElement("div");
        comfortRow.className = "home-comfort-row";
        const comfortLabel = document.createElement("span");
        comfortLabel.className = "home-metric-label";
        comfortLabel.textContent = "Wskaźnik komfortu:";
        const comfortMark = document.createElement("span");
        comfortMark.className = "home-comfort home-comfort--" + comfort.level;
        comfortMark.textContent = comfort.symbol;
        comfortMark.setAttribute("role", "img");
        comfortMark.setAttribute("aria-label", comfort.label);
        comfortRow.append(comfortLabel, comfortMark);
        card.appendChild(comfortRow);
      }
      if (device.quality && device.quality.status && device.quality.status !== "ok") {
        const quality = document.createElement("p");
        quality.className = "home-card-status";
        quality.textContent = "Jakość danych: " + device.quality.status;
        card.appendChild(quality);
      }
      root.appendChild(card);
    });
    $("homeUpdatedAt").textContent = "Ostatnia aktualizacja: " + dateTime(payload.updated_at, {hour:"2-digit", minute:"2-digit", second:"2-digit"});
  }

  function renderHomeHistory(payload) {
    homeHistoryData = payload;
    timezone = (payload.site && payload.site.timezone) || timezone;
    const root = $("homeAirDevices");
    const devices = Array.isArray(payload.devices) ? payload.devices : [];
    $("homeAirHistoryPanel").hidden = devices.length === 0;
    root.replaceChildren();
    devices.forEach((device) => {
      const deviceSection = document.createElement("section");
      deviceSection.className = "home-air-device";
      const title = document.createElement("h3");
      title.textContent = device.name;
      const charts = document.createElement("div");
      charts.className = "home-air-charts";
      deviceSection.append(title, charts);
      const idPrefix = String(device.key || "air").replace(/[^a-zA-Z0-9_-]/g, "-") + "-";
      [
        ["co2", "CO₂", "ppm"],
        ["voc", "VOC", "ppb"],
        ["formaldehyde", "Formaldehyd", "µg/m³"]
      ].forEach(([metric, label, unit]) => {
        const chartCard = document.createElement("div");
        chartCard.className = "home-air-chart";
        const heading = document.createElement("h4");
        heading.textContent = label;
        const graph = document.createElement("div");
        graph.className = "graph";
        graph.setAttribute("aria-label", "Historia: " + label);
        chartCard.append(heading, graph);
        charts.appendChild(chartCard);
        chart(
          graph,
          device.points || [],
          metric,
          unit,
          payload.bucket_seconds,
          {
            period: payload.period || homeHistoryPeriod,
            range: payload,
            metricLabel: label,
            idPrefix,
            connectGaps: true
          }
        );
      });
      root.appendChild(deviceSection);
    });
  }

  async function loadHomeHistory() {
    try {
      const response = await fetch(
        "/api/v1/local/home/history?period=" + encodeURIComponent(homeHistoryPeriod),
        {cache:"no-store"}
      );
      if (response.status === 404) {
        $("homeAirHistoryPanel").hidden = true;
        return;
      }
      if (!response.ok) throw new Error("Serwer nie zwrócił historii jakości powietrza");
      renderHomeHistory(await response.json());
    } catch (_error) {
      if (!homeHistoryData) return;
    }
  }

  async function loadHome() {
    try {
      const response = await fetch("/api/v1/local/home/current", {cache:"no-store"});
      if (response.status === 404) {
        $("homeTab").hidden = true;
        if ($("homeView").hidden === false) showDashboardView("weather");
        if (homeTimer) window.clearInterval(homeTimer);
        if (homeHistoryTimer) window.clearInterval(homeHistoryTimer);
        return;
      }
      if (!response.ok) throw new Error("Serwer nie zwrócił danych domowych");
      renderHome(await response.json());
      $("homeTab").hidden = false;
    } catch (_error) {
      $("homeStatus").textContent = "Nie udało się teraz pobrać danych domowych.";
    }
  }

  function showDashboardView(view) {
    const home = view === "home";
    $("weatherView").hidden = home;
    $("weatherFooter").hidden = home;
    $("homeView").hidden = !home;
    $("homeFooter").hidden = !home;
    $("weatherTab").setAttribute("aria-pressed", String(!home));
    $("homeTab").setAttribute("aria-pressed", String(home));
    if (home) {
      renderHomeHistory(homeHistoryData || {devices: []});
      loadHomeHistory();
    } else {
      render();
    }
  }

  $("weatherTab").addEventListener("click", () => showDashboardView("weather"));
  $("homeTab").addEventListener("click", () => showDashboardView("home"));
  document.querySelectorAll("[data-home-period]").forEach((button) => {
    button.addEventListener("click", () => {
      homeHistoryPeriod = button.dataset.homePeriod;
      document.querySelectorAll("[data-home-period]").forEach((item) => {
        item.setAttribute("aria-pressed", String(item === button));
      });
      loadHomeHistory();
    });
  });

  $("sensorSelect").addEventListener("change",()=>{selectedDeviceKey=$("sensorSelect").value;render();});
  window.addEventListener("resize",()=>{
    clearTimeout(resizeTimer);
    resizeTimer=setTimeout(()=>{
      if($("homeView").hidden) render();
      else if(homeHistoryData) renderHomeHistory(homeHistoryData);
    },120);
  });
  load();
  loadTransit();
  loadHome();
  loadHomeHistory();
  homeTimer = window.setInterval(loadHome, 30000);
  homeHistoryTimer = window.setInterval(loadHomeHistory, 60000);
  window.setInterval(load,60000);
})();
</script>
</body>
</html>
"""
