/*
 * MAX! Cube Evolution – week program editor.
 *
 * One file for the sidebar panel <maxcube-week-panel> and the dashboard card
 * <maxcube-week-card>. Vanilla web components, no external libraries.
 *
 * Editing: drag the boundary between two blocks (5-minute steps), click a
 * block to set its temperature or times, double-click (or long-press) to
 * split a block. Up to 13 blocks per day (what the thermostats store).
 */
(() => {
  const DAYS = ["mo", "di", "mi", "do", "fr", "sa", "so"];
  const DAY_LABEL = { mo: "Mo", di: "Di", mi: "Mi", do: "Do", fr: "Fr", sa: "Sa", so: "So" };
  const DAY_NAME = { mo: "Montag", di: "Dienstag", mi: "Mittwoch", do: "Donnerstag", fr: "Freitag", sa: "Samstag", so: "Sonntag" };
  const DAY_END = 1440;
  const STEP = 5;
  const MAX_BLOCKS = 13;
  const MIN_T = 4.5;
  const MAX_T = 30.5;
  const DOMAIN = "maxcube_evolution";

  const pad = (n) => String(n).padStart(2, "0");
  const hhmm = (m) => `${pad(Math.floor(m / 60))}:${pad(m % 60)}`;
  const parseHHMM = (s) => {
    const [h, m] = String(s).split(":").map((x) => parseInt(x, 10));
    return (h || 0) * 60 + (m || 0);
  };
  const snap = (m) => Math.round(m / STEP) * STEP;
  const clone = (x) => JSON.parse(JSON.stringify(x));
  const fmtT = (t) => `${Number(t).toFixed(1).replace(".", ",")} °C`;
  // Cool temperatures in blues (colder = deeper), warm ones in orange to red.
  const tempColor = (t) => {
    if (t < 19) {
      const f = Math.min(1, Math.max(0, (t - 10) / 9));
      return `hsl(212, 62%, ${34 + f * 26}%)`;
    }
    const f = Math.min(1, Math.max(0, (t - 19) / 7));
    return `hsl(${34 - f * 30}, 82%, ${54 - f * 6}%)`;
  };
  const fmtDuration = (s) => {
    if (!s) return "fertig";
    if (s < 90) return "unter 2 min";
    const h = Math.floor(s / 3600);
    const m = Math.round((s % 3600) / 60);
    return h ? `ca. ${h} h ${pad(m)} min` : `ca. ${m} min`;
  };
  const normalize = (blocks) => {
    const out = [];
    for (const b of blocks) {
      if (out.length && out[out.length - 1].temp === b.temp) out[out.length - 1].until = b.until;
      else out.push({ until: b.until, temp: b.temp });
    }
    if (out.length) out[out.length - 1].until = DAY_END;
    return out;
  };
  const defaultDay = () => [{ until: 360, temp: 17 }, { until: 1320, temp: 21 }, { until: DAY_END, temp: 17 }];

  const STYLE = `
    :host { display: block; font-family: var(--paper-font-body1_-_font-family, Roboto, sans-serif); color: var(--primary-text-color, #212121); }
    .week { display: grid; grid-template-columns: 44px 1fr var(--mcw-tools, 92px); gap: 6px 8px; align-items: center; }
    .axis { grid-column: 2; position: relative; height: 18px; font-size: 11px; color: var(--secondary-text-color, #727272); }
    .axis span { position: absolute; transform: translateX(-50%); }
    .day { font-weight: 600; text-align: right; }
    .day .pend { display: block; font-size: 10px; font-weight: 400; color: var(--warning-color, #ff9800); }
    .bar { position: relative; height: 42px; border-radius: 6px; overflow: hidden; background: var(--divider-color, #e0e0e0); touch-action: none; user-select: none; }
    .bar.dirty { outline: 2px solid var(--primary-color, #03a9f4); outline-offset: 1px; }
    .blk { position: absolute; top: 0; bottom: 0; display: flex; align-items: center; justify-content: center; font-size: 12px; color: #fff; text-shadow: 0 1px 2px rgba(0,0,0,.45); cursor: pointer; overflow: hidden; white-space: nowrap; border-right: 1px solid rgba(255,255,255,.6); box-sizing: border-box; }
    .grip { position: absolute; top: 0; bottom: 0; width: 14px; margin-left: -7px; cursor: ew-resize; z-index: 2; }
    .grip::after { content: ""; position: absolute; left: 6px; top: 8px; bottom: 8px; width: 2px; border-radius: 1px; background: rgba(255,255,255,.95); box-shadow: 0 0 2px rgba(0,0,0,.5); }
    .tip { position: absolute; top: -2px; transform: translate(-50%, -100%); background: var(--primary-text-color, #212121); color: var(--card-background-color, #fff); font-size: 11px; padding: 2px 5px; border-radius: 4px; pointer-events: none; z-index: 3; }
    .tools { display: flex; gap: 4px; flex-wrap: wrap; justify-content: flex-end; }
    button { font: inherit; font-size: 12px; border: 1px solid var(--divider-color, #ccc); background: var(--card-background-color, #fff); color: var(--primary-text-color, #212121); border-radius: 6px; padding: 4px 8px; cursor: pointer; }
    button.primary { background: var(--primary-color, #03a9f4); border-color: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); }
    button:disabled { opacity: .45; cursor: default; }
    .actions { display: flex; gap: 8px; justify-content: flex-end; margin-top: 12px; flex-wrap: wrap; align-items: center; }
    .note { font-size: 12px; color: var(--secondary-text-color, #727272); margin-right: auto; }
    .banner { border-radius: 8px; padding: 10px 12px; margin: 0 0 12px; font-size: 13px; }
    .banner.warn { background: rgba(255,152,0,.15); border: 1px solid var(--warning-color, #ff9800); }
    .banner.err { background: rgba(219,68,55,.12); border: 1px solid var(--error-color, #db4437); }
    .pop { position: fixed; inset: 0; background: rgba(0,0,0,.35); display: flex; align-items: center; justify-content: center; z-index: 10; }
    .dlg { background: var(--card-background-color, #fff); color: var(--primary-text-color, #212121); border-radius: 12px; padding: 16px; width: min(340px, 92vw); box-shadow: 0 6px 24px rgba(0,0,0,.3); }
    .dlg h3 { margin: 0 0 12px; font-size: 16px; }
    .row { display: flex; align-items: center; gap: 8px; margin: 10px 0; }
    .row label { width: 92px; font-size: 13px; }
    .row input[type=time] { font: inherit; padding: 4px; }
    .temp { display: flex; align-items: center; gap: 6px; }
    .temp b { min-width: 70px; text-align: center; font-size: 18px; }
    .sl { display: grid; grid-template-columns: 1fr; gap: 4px; margin: 4px 0 8px; }
    .slrow { display: grid; grid-template-columns: 60px 1fr 60px 1fr 64px; gap: 6px; align-items: center; font-size: 12px; }
    .slrow input[type=range] { width: 100%; }
    .daytitle { font-weight: 600; margin-top: 8px; }
    .legend { display: flex; gap: 6px; align-items: center; font-size: 11px; color: var(--secondary-text-color, #727272); margin-top: 8px; }
    .legend i { display: inline-block; width: 120px; height: 8px; border-radius: 4px; background: linear-gradient(90deg, ${tempColor(12)}, ${tempColor(18)}, ${tempColor(24)}); }
  `;

  /* ------------------------------------------------------------------ */
  /* Editor for one room                                                */
  /* ------------------------------------------------------------------ */
  class MaxcubeWeekEditor extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this.mode = "drag";
      this.room = null;
      this.days = {};
      this.base = {};
      this.drag = null;
      this.message = "";
      this._lastWidth = 0;
      // Re-render when the available width changes noticeably (labels, buttons).
      this._resize = new ResizeObserver(() => {
        const w = this.getBoundingClientRect().width;
        if (this.room && !this.dragMoved && Math.abs(w - this._lastWidth) > 24 && !this.shadowRoot.querySelector(".pop")) {
          this.render();
        }
      });
      this._resize.observe(this);
    }

    setRoom(room, mode) {
      const sameRoom = this.room && room && this.room.id === room.id;
      const dirty = sameRoom && this.isDirty();
      this.room = room;
      this.mode = mode || this.mode;
      if (!dirty) {
        const source = {};
        for (const d of DAYS) {
          const pending = room && room.pending && room.pending[d];
          const prog = pending ? pending.program : room && room.program && room.program[d];
          source[d] = prog && prog.length ? clone(prog) : defaultDay();
        }
        this.base = clone(source);
        this.days = source;
      }
      this.render();
    }

    isDirty() {
      return DAYS.some((d) => JSON.stringify(normalize(this.days[d] || [])) !== JSON.stringify(normalize(this.base[d] || [])));
    }

    dirtyDays() {
      return DAYS.filter((d) => JSON.stringify(normalize(this.days[d] || [])) !== JSON.stringify(normalize(this.base[d] || [])));
    }

    emit(name, detail) {
      this.dispatchEvent(new CustomEvent(name, { detail, bubbles: true, composed: true }));
    }

    render() {
      const r = this.room;
      if (!r) {
        this.shadowRoot.innerHTML = `<style>${STYLE}</style><div class="note">Kein Raum gewählt.</div>`;
        return;
      }
      const pendingDays = Object.keys(r.pending || {});
      const banners = [];
      if (r.locked) banners.push(`<div class="banner warn"><b>Raum gesperrt:</b> ${r.locked}<br>Geänderte Tage warten, bis der Raum frei ist.</div>`);
      if (!r.program) banners.push(`<div class="banner warn">Das Programm dieses Raums ist noch nicht gelesen. Es wird beim nächsten Verbindungsaufbau zum Cube (spätestens nach 10 Minuten) geladen. Bis dahin wird ein Beispielprogramm angezeigt.</div>`);
      if (this.message) banners.push(this.message);
      const body = this.mode === "slider" ? this.renderSliders(pendingDays) : this.renderBars(pendingDays);
      const dirty = this.dirtyDays();
      this.shadowRoot.innerHTML = `<style>${STYLE}</style>${banners.join("")}${body}
        <div class="legend">kalt <i></i> warm · Ziehen: Grenze verschieben (5 min) · Klick: Block bearbeiten · Doppelklick (Handy: lange drücken): Block teilen</div>
        <div class="actions">
          <span class="note">${dirty.length ? `Geändert: ${dirty.map((d) => DAY_LABEL[d]).join(", ")}` : "Keine Änderungen"}</span>
          <button id="reset" ${dirty.length ? "" : "disabled"}>Verwerfen</button>
          <button id="save" class="primary" ${dirty.length ? "" : "disabled"}>Übertragen</button>
        </div>`;
      this.bind();
    }

    renderBars(pendingDays) {
      const ticks = [0, 3, 6, 9, 12, 15, 18, 21, 24].map((h) => `<span style="left:${(h / 24) * 100}%">${h}</span>`).join("");
      let html = `<div class="week"><div></div><div class="axis">${ticks}</div><div></div>`;
      const width = this.getBoundingClientRect().width || 800;
      this._lastWidth = width;
      const narrow = width < 600;
      const barPx = Math.max(120, width - 44 - (narrow ? 34 : 92) - 16);
      this.style.setProperty("--mcw-tools", narrow ? "34px" : "92px");
      for (const d of DAYS) {
        const blocks = this.days[d];
        const dirty = this.dirtyDays().includes(d);
        let start = 0;
        let inner = "";
        blocks.forEach((b, i) => {
          const left = (start / DAY_END) * 100;
          const width = ((b.until - start) / DAY_END) * 100; // percent of the bar
          inner += `<div class="blk" data-day="${d}" data-i="${i}" style="left:${left}%;width:${width}%;background:${tempColor(b.temp)}" title="${hhmm(start)}–${hhmm(b.until)} · ${fmtT(b.temp)}">${(width / 100) * barPx > 58 ? fmtT(b.temp) : (width / 100) * barPx > 30 ? Math.round(b.temp) + "°" : ""}</div>`;
          if (i < blocks.length - 1) inner += `<div class="grip" data-day="${d}" data-i="${i}" style="left:${(b.until / DAY_END) * 100}%"></div>`;
          start = b.until;
        });
        const pend = pendingDays.includes(d) ? `<span class="pend">${r_status(this.room, d)}</span>` : "";
        html += `<div class="day">${DAY_LABEL[d]}${pend}</div>
          <div class="bar ${dirty ? "dirty" : ""}" data-day="${d}">${inner}</div>
          <div class="tools"><button data-copy="${d}" title="${DAY_NAME[d]} auf andere Tage kopieren">${narrow ? "⧉" : "Kopieren…"}</button></div>`;
      }
      return html + `</div>`;
    }

    renderSliders(pendingDays) {
      let html = "";
      for (const d of DAYS) {
        const blocks = this.days[d];
        const pend = pendingDays.includes(d) ? ` <span style="color:var(--warning-color,#ff9800);font-weight:400">(${r_status(this.room, d)})</span>` : "";
        html += `<div class="daytitle">${DAY_NAME[d]}${pend} <button data-copy="${d}">Kopieren…</button> <button data-add="${d}" ${blocks.length >= MAX_BLOCKS ? "disabled" : ""}>+ Block</button></div><div class="sl">`;
        let start = 0;
        blocks.forEach((b, i) => {
          const last = i === blocks.length - 1;
          html += `<div class="slrow" style="border-left:6px solid ${tempColor(b.temp)};padding-left:6px">
            <span>${hhmm(start)}–</span>
            <input type="range" min="${start + STEP}" max="${DAY_END}" step="${STEP}" value="${b.until}" data-until="${d}:${i}" ${last ? "disabled" : ""}>
            <b>${hhmm(b.until)}</b>
            <input type="range" min="${MIN_T}" max="${MAX_T}" step="0.5" value="${b.temp}" data-temp="${d}:${i}">
            <b>${fmtT(b.temp)}</b></div>`;
          start = b.until;
        });
        html += `</div>`;
      }
      return html;
    }

    bind() {
      const root = this.shadowRoot;
      root.getElementById("save").onclick = () => this.emit("week-save", { room: this.room, days: this.payload() });
      root.getElementById("reset").onclick = () => { this.days = clone(this.base); this.message = ""; this.render(); };
      root.querySelectorAll("[data-copy]").forEach((el) => (el.onclick = () => this.openCopy(el.dataset.copy)));
      root.querySelectorAll("[data-add]").forEach((el) => (el.onclick = () => this.addBlock(el.dataset.add)));
      if (this.mode === "slider") {
        root.querySelectorAll("[data-until]").forEach((el) => {
          el.oninput = () => {
            const [d, i] = el.dataset.until.split(":");
            this.setUntil(d, +i, +el.value, true);
            el.nextElementSibling.textContent = hhmm(+el.value);
          };
          el.onchange = () => this.render();
        });
        root.querySelectorAll("[data-temp]").forEach((el) => {
          el.oninput = () => {
            const [d, i] = el.dataset.temp.split(":");
            this.days[d][+i].temp = +el.value;
            el.nextElementSibling.textContent = fmtT(+el.value);
          };
          el.onchange = () => { this.days[el.dataset.temp.split(":")[0]] = normalize(this.days[el.dataset.temp.split(":")[0]]); this.render(); };
        });
        return;
      }
      root.querySelectorAll(".grip").forEach((g) => g.addEventListener("pointerdown", (e) => this.startDrag(e, g)));
      root.querySelectorAll(".blk").forEach((b) => {
        // A single click waits briefly so that a double click can split instead.
        let clickTimer = null;
        b.addEventListener("click", () => {
          if (this.dragMoved) return;
          clearTimeout(clickTimer);
          clickTimer = setTimeout(() => this.openBlock(b.dataset.day, +b.dataset.i), 260);
        });
        b.addEventListener("dblclick", (e) => { clearTimeout(clickTimer); this.split(b.dataset.day, e); });
        let timer = null;
        b.addEventListener("pointerdown", (e) => { if (e.pointerType === "touch") timer = setTimeout(() => { timer = null; this.split(b.dataset.day, e); }, 600); });
        b.addEventListener("pointerup", () => { if (timer) clearTimeout(timer); });
        b.addEventListener("pointerleave", () => { if (timer) clearTimeout(timer); });
      });
    }

    minuteAt(bar, clientX) {
      const rect = bar.getBoundingClientRect();
      return snap(((clientX - rect.left) / rect.width) * DAY_END);
    }

    startDrag(e, grip) {
      e.preventDefault();
      e.stopPropagation();
      const day = grip.dataset.day;
      const i = +grip.dataset.i;
      const bar = grip.parentElement;
      this.dragMoved = false;
      grip.setPointerCapture(e.pointerId);
      const tip = document.createElement("div");
      tip.className = "tip";
      bar.appendChild(tip);
      const move = (ev) => {
        this.dragMoved = true;
        const m = this.setUntil(day, i, this.minuteAt(bar, ev.clientX), false);
        const pct = (m / DAY_END) * 100;
        grip.style.left = `${pct}%`;
        const blocks = bar.querySelectorAll(".blk");
        const prevStart = i === 0 ? 0 : this.days[day][i - 1].until;
        blocks[i].style.width = `${((m - prevStart) / DAY_END) * 100}%`;
        blocks[i + 1].style.left = `${pct}%`;
        blocks[i + 1].style.width = `${((this.days[day][i + 1].until - m) / DAY_END) * 100}%`;
        tip.style.left = `${pct}%`;
        tip.textContent = hhmm(m);
      };
      const up = () => {
        grip.removeEventListener("pointermove", move);
        grip.removeEventListener("pointerup", up);
        grip.removeEventListener("pointercancel", up);
        this.days[day] = normalize(this.days[day]);
        setTimeout(() => (this.dragMoved = false), 0);
        this.render();
      };
      grip.addEventListener("pointermove", move);
      grip.addEventListener("pointerup", up);
      grip.addEventListener("pointercancel", up);
    }

    setUntil(day, i, minute, normalizeAfter) {
      const blocks = this.days[day];
      const lo = (i === 0 ? 0 : blocks[i - 1].until) + STEP;
      const hi = blocks[i + 1].until - STEP;
      const m = Math.min(hi, Math.max(lo, snap(minute)));
      blocks[i].until = m;
      if (normalizeAfter) this.days[day] = blocks;
      return m;
    }

    split(day, e) {
      const blocks = this.days[day];
      if (blocks.length >= MAX_BLOCKS) {
        this.flash(`Höchstens ${MAX_BLOCKS} Blöcke pro Tag – mehr Schaltpunkte speichern die Thermostate nicht.`);
        return;
      }
      const bar = this.shadowRoot.querySelector(`.bar[data-day="${day}"]`);
      const m = this.minuteAt(bar, e.clientX);
      let start = 0;
      for (let i = 0; i < blocks.length; i++) {
        const b = blocks[i];
        if (m > start + STEP && m < b.until - STEP + 1 && m < b.until) {
          const other = b.temp >= 19 ? Math.max(MIN_T, b.temp - 4) : Math.min(MAX_T, b.temp + 4);
          blocks.splice(i, 0, { until: m, temp: b.temp });
          blocks[i + 1].temp = other;
          this.render();
          this.openBlock(day, i + 1);
          return;
        }
        start = b.until;
      }
    }

    addBlock(day) {
      const blocks = this.days[day];
      if (blocks.length >= MAX_BLOCKS) return;
      const lastStart = blocks.length > 1 ? blocks[blocks.length - 2].until : 0;
      const mid = snap(lastStart + (DAY_END - lastStart) / 2);
      if (mid - lastStart < STEP) return;
      const lastTemp = blocks[blocks.length - 1].temp;
      blocks.splice(blocks.length - 1, 0, { until: mid, temp: lastTemp });
      blocks[blocks.length - 1].temp = lastTemp >= 19 ? lastTemp - 4 : lastTemp + 4;
      this.render();
    }

    flash(text) {
      this.message = `<div class="banner err">${text}</div>`;
      this.render();
      setTimeout(() => { this.message = ""; this.render(); }, 4000);
    }

    openBlock(day, i) {
      const blocks = this.days[day];
      const start = i === 0 ? 0 : blocks[i - 1].until;
      const b = blocks[i];
      let temp = b.temp;
      const pop = document.createElement("div");
      pop.className = "pop";
      pop.innerHTML = `<div class="dlg"><h3>${DAY_NAME[day]}, Block ${i + 1} von ${blocks.length}</h3>
        <div class="row"><label>Von</label><input type="time" step="300" id="from" value="${hhmm(start)}" ${i === 0 ? "disabled" : ""}></div>
        <div class="row"><label>Bis</label><input type="time" step="300" id="to" value="${b.until >= DAY_END ? "23:59" : hhmm(b.until)}" ${i === blocks.length - 1 ? "disabled" : ""}></div>
        <div class="row"><label>Temperatur</label><div class="temp"><button id="minus">−</button><b id="t">${fmtT(temp)}</b><button id="plus">+</button></div></div>
        <div class="actions"><button id="del" ${blocks.length < 2 ? "disabled" : ""}>Block löschen</button><button id="cancel">Abbrechen</button><button id="ok" class="primary">OK</button></div></div>`;
      this.shadowRoot.appendChild(pop);
      const $ = (id) => pop.querySelector("#" + id);
      const show = () => ($("t").textContent = fmtT(temp));
      $("minus").onclick = () => { temp = Math.max(MIN_T, temp - 0.5); show(); };
      $("plus").onclick = () => { temp = Math.min(MAX_T, temp + 0.5); show(); };
      $("cancel").onclick = () => pop.remove();
      pop.onclick = (e) => { if (e.target === pop) pop.remove(); };
      $("del").onclick = () => {
        blocks.splice(i, 1);
        if (i > 0 && i === blocks.length) blocks[i - 1].until = DAY_END;
        this.days[day] = normalize(blocks);
        pop.remove();
        this.render();
      };
      $("ok").onclick = () => {
        b.temp = temp;
        if (i > 0) this.setUntil(day, i - 1, parseHHMM($("from").value), true);
        if (i < blocks.length - 1) this.setUntil(day, i, parseHHMM($("to").value), true);
        this.days[day] = normalize(blocks);
        pop.remove();
        this.render();
      };
    }

    openCopy(day) {
      const pop = document.createElement("div");
      pop.className = "pop";
      const boxes = DAYS.filter((d) => d !== day).map((d) => `<label style="display:inline-flex;gap:4px;margin:4px 10px 4px 0"><input type="checkbox" value="${d}">${DAY_LABEL[d]}</label>`).join("");
      pop.innerHTML = `<div class="dlg"><h3>${DAY_NAME[day]} kopieren nach</h3><div>${boxes}</div>
        <div class="actions" style="justify-content:flex-start"><button data-set="mo,di,mi,do,fr">Mo–Fr</button><button data-set="sa,so">Sa–So</button><button data-set="mo,di,mi,do,fr,sa,so">Alle</button></div>
        <div class="actions"><button id="cancel">Abbrechen</button><button id="ok" class="primary">Kopieren</button></div></div>`;
      this.shadowRoot.appendChild(pop);
      pop.querySelectorAll("[data-set]").forEach((b) => (b.onclick = () => {
        const set = b.dataset.set.split(",");
        pop.querySelectorAll("input").forEach((c) => (c.checked = set.includes(c.value)));
      }));
      pop.querySelector("#cancel").onclick = () => pop.remove();
      pop.onclick = (e) => { if (e.target === pop) pop.remove(); };
      pop.querySelector("#ok").onclick = () => {
        pop.querySelectorAll("input:checked").forEach((c) => (this.days[c.value] = clone(this.days[day])));
        pop.remove();
        this.render();
      };
    }

    payload() {
      const out = {};
      for (const d of this.dirtyDays()) out[d] = normalize(this.days[d]);
      return out;
    }
  }

  function r_status(room, day) {
    const p = room && room.pending && room.pending[day];
    if (!p) return "";
    return p.status === "wird gesendet" ? "wird gesendet" : p.attempts ? `wartet (Versuch ${p.attempts + 1})` : "wartet";
  }

  /* ------------------------------------------------------------------ */
  /* Shared data access                                                  */
  /* ------------------------------------------------------------------ */
  async function loadCubes(hass) {
    const res = await hass.callWS({ type: `${DOMAIN}/week/get` });
    return res.cubes || [];
  }

  async function saveRoom(hass, cube, room, days) {
    return hass.callWS({ type: `${DOMAIN}/week/set`, entry_id: cube.entry_id, room_id: room.id, days });
  }

  function queueText(cube) {
    const q = cube.queue || {};
    if (!q.days) return `Alles übertragen · Funkauslastung ${cube.duty_cycle ?? "?"} %`;
    return `Warteschlange: ${q.days} Tag(e), ${q.telegrams} Funkbefehle · noch ${fmtDuration(q.eta_seconds)} · Funkauslastung ${cube.duty_cycle ?? "?"} %` +
      (q.last_error ? ` · Letzter Fehler: ${q.last_error}` : "");
  }

  const SHELL_STYLE = `
    :host { display: block; }
    .wrap { max-width: 1100px; margin: 0 auto; padding: 16px; }
    .card { background: var(--card-background-color, #fff); border-radius: var(--ha-card-border-radius, 12px); box-shadow: var(--ha-card-box-shadow, 0 1px 3px rgba(0,0,0,.15)); padding: 16px; }
    h1 { font-size: 22px; font-weight: 400; margin: 4px 0 12px; color: var(--primary-text-color, #212121); }
    h2 { font-size: 16px; margin: 0 0 12px; color: var(--primary-text-color, #212121); }
    .tabs { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 12px; }
    .tabs button { font: inherit; border: 1px solid var(--divider-color, #ccc); background: var(--card-background-color, #fff); color: var(--primary-text-color, #212121); border-radius: 16px; padding: 6px 12px; cursor: pointer; }
    .tabs button.on { background: var(--primary-color, #03a9f4); border-color: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); }
    .tabs .dot { color: var(--warning-color, #ff9800); }
    .status { font-size: 13px; color: var(--secondary-text-color, #727272); margin: 0 0 12px; }
    .ok { color: var(--success-color, #43a047); }
    .err { color: var(--error-color, #db4437); }
    .modes { float: right; font-size: 13px; }
    .modes button { font: inherit; font-size: 12px; border: 1px solid var(--divider-color, #ccc); background: none; color: var(--primary-text-color, #212121); border-radius: 6px; padding: 3px 8px; cursor: pointer; }
    .modes button.on { background: var(--secondary-background-color, #eee); }
  `;

  /* ------------------------------------------------------------------ */
  /* Sidebar panel                                                       */
  /* ------------------------------------------------------------------ */
  class MaxcubeWeekPanel extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this.cubes = [];
      this.cubeIndex = 0;
      this.roomId = null;
      this.mode = localStorageGet("maxcube-week-mode") || "drag";
      this.status = "";
    }

    set hass(hass) {
      const first = !this._hass;
      this._hass = hass;
      if (first) { this.build(); this.refresh(); this.timer = setInterval(() => this.refresh(), 15000); }
    }

    disconnectedCallback() { clearInterval(this.timer); }

    build() {
      this.shadowRoot.innerHTML = `<style>${SHELL_STYLE}</style><div class="wrap"><h1>MAX! Wochenprogramm</h1>
        <div class="card"><div class="modes">Bedienung: <button data-mode="drag">Ziehen</button> <button data-mode="slider">Schieberegler</button></div>
        <div class="tabs" id="tabs"></div><div class="status" id="status"></div><maxcube-week-editor id="ed"></maxcube-week-editor></div></div>`;
      this.editor = this.shadowRoot.getElementById("ed");
      this.editor.addEventListener("week-save", (e) => this.save(e.detail));
      this.shadowRoot.querySelectorAll("[data-mode]").forEach((b) => (b.onclick = () => {
        this.mode = b.dataset.mode;
        localStorageSet("maxcube-week-mode", this.mode);
        this.update();
      }));
    }

    async refresh() {
      try {
        this.cubes = await loadCubes(this._hass);
        this.update();
      } catch (err) {
        this.shadowRoot.getElementById("status").innerHTML = `<span class="err">Fehler beim Laden: ${err.message || err}</span>`;
      }
    }

    update() {
      const cube = this.cubes[this.cubeIndex];
      const tabs = this.shadowRoot.getElementById("tabs");
      this.shadowRoot.querySelectorAll("[data-mode]").forEach((b) => b.classList.toggle("on", b.dataset.mode === this.mode));
      if (!cube) { tabs.innerHTML = ""; this.shadowRoot.getElementById("status").textContent = "Kein MAX! Cube eingerichtet."; return; }
      if (this.roomId === null || !cube.rooms.some((r) => r.id === this.roomId)) this.roomId = cube.rooms.length ? cube.rooms[0].id : null;
      tabs.innerHTML = cube.rooms.map((r) => `<button data-room="${r.id}" class="${r.id === this.roomId ? "on" : ""}">${r.name}${Object.keys(r.pending || {}).length ? ' <span class="dot">●</span>' : ""}${r.locked ? " 🔒" : ""}</button>`).join("");
      tabs.querySelectorAll("button").forEach((b) => (b.onclick = () => {
        if (this.editor.isDirty() && !confirm("Ungespeicherte Änderungen verwerfen?")) return;
        this.roomId = +b.dataset.room;
        this.editor.room = null;
        this.update();
      }));
      this.shadowRoot.getElementById("status").innerHTML = (this.status ? this.status + "<br>" : "") + queueText(cube) +
        (cube.maintenance_active ? " · <b>Wartungsmodus: MAX!-Software verbunden, Übertragung pausiert</b>" : "");
      const room = cube.rooms.find((r) => r.id === this.roomId);
      this.editor.setRoom(room, this.mode);
    }

    async save(detail) {
      const cube = this.cubes[this.cubeIndex];
      try {
        const res = await saveRoom(this._hass, cube, detail.room, detail.days);
        this.status = res.queued.length
          ? `<span class="ok">${res.queued.length} Tag(e) in die Warteschlange gestellt. Sie werden schonend übertragen.</span>`
          : `<span class="ok">Keine Änderung gegenüber dem Cube.</span>`;
        this.editor.room = null;
        this.cubes[this.cubeIndex] = res.snapshot;
        this.update();
      } catch (err) {
        this.status = `<span class="err">Nicht übernommen: ${err.message || err}</span>`;
        this.update();
      }
    }
  }

  /* ------------------------------------------------------------------ */
  /* Dashboard card                                                      */
  /* ------------------------------------------------------------------ */
  class MaxcubeWeekCard extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this.status = "";
    }

    static getStubConfig() { return { room: "", mode: "drag" }; }

    setConfig(config) {
      this.config = { mode: "drag", ...config };
    }

    getCardSize() { return 6; }

    set hass(hass) {
      const first = !this._hass;
      this._hass = hass;
      if (first) { this.build(); this.refresh(); this.timer = setInterval(() => this.refresh(), 30000); }
    }

    disconnectedCallback() { clearInterval(this.timer); }

    build() {
      this.shadowRoot.innerHTML = `<style>${SHELL_STYLE}</style><ha-card><div class="card" style="box-shadow:none"><h2 id="title">MAX! Wochenprogramm</h2>
        <div class="status" id="status"></div><maxcube-week-editor id="ed"></maxcube-week-editor></div></ha-card>`;
      this.editor = this.shadowRoot.getElementById("ed");
      this.editor.addEventListener("week-save", (e) => this.save(e.detail));
    }

    findRoom() {
      const want = String(this.config.room || "").trim().toLowerCase();
      for (const cube of this.cubes || []) {
        const room = cube.rooms.find((r) => String(r.id) === want || r.name.toLowerCase() === want) || (!want && cube.rooms[0]);
        if (room) return { cube, room };
      }
      return {};
    }

    async refresh() {
      try {
        this.cubes = await loadCubes(this._hass);
        this.update();
      } catch (err) {
        this.shadowRoot.getElementById("status").innerHTML = `<span class="err">Fehler: ${err.message || err}</span>`;
      }
    }

    update() {
      const { cube, room } = this.findRoom();
      const title = this.shadowRoot.getElementById("title");
      if (!room) {
        title.textContent = "MAX! Wochenprogramm";
        this.shadowRoot.getElementById("status").textContent = `Raum „${this.config.room}“ nicht gefunden.`;
        return;
      }
      title.textContent = `Wochenprogramm ${room.name}`;
      this.shadowRoot.getElementById("status").innerHTML = (this.status ? this.status + "<br>" : "") + queueText(cube);
      this.editor.setRoom(room, this.config.mode === "slider" ? "slider" : "drag");
    }

    async save(detail) {
      const { cube } = this.findRoom();
      try {
        const res = await saveRoom(this._hass, cube, detail.room, detail.days);
        this.status = res.queued.length ? `<span class="ok">${res.queued.length} Tag(e) werden übertragen.</span>` : `<span class="ok">Keine Änderung.</span>`;
        this.editor.room = null;
        const index = this.cubes.indexOf(cube);
        this.cubes[index] = res.snapshot;
        this.update();
      } catch (err) {
        this.status = `<span class="err">Nicht übernommen: ${err.message || err}</span>`;
        this.update();
      }
    }
  }

  function localStorageGet(key) { try { return window.localStorage.getItem(key); } catch (e) { return null; } }
  function localStorageSet(key, value) { try { window.localStorage.setItem(key, value); } catch (e) { /* ignore */ } }

  const define = (name, cls) => { if (!customElements.get(name)) customElements.define(name, cls); };
  define("maxcube-week-editor", MaxcubeWeekEditor);
  define("maxcube-week-panel", MaxcubeWeekPanel);
  define("maxcube-week-card", MaxcubeWeekCard);
  window.customCards = window.customCards || [];
  if (!window.customCards.some((c) => c.type === "maxcube-week-card")) {
    window.customCards.push({
      type: "maxcube-week-card",
      name: "MAX! Wochenprogramm",
      description: "Wochenprogramm eines Raums grafisch bearbeiten (Ziehen oder Schieberegler).",
    });
  }
})();
