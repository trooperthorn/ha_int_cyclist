// Cycle gauge card for Cyclist.
// Adapted from menstruation-gauge-card.js in nremey/HA_menstrual_gauge.
// MIT License, Copyright (c) 2026 nremey.

class CyclistCard extends HTMLElement {
  static getStubConfig() {
    return {
      entity: 'sensor.cyclist_cycle_day'
    };
  }

  setConfig(config) {
    if (!config || !config.entity) {
      throw new Error('entity is required');
    }
    this._config = {
      show_editor: true,
      ...config
    };
    this._viewDate = new Date();
    this._editorOpen = false;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  static getConfigForm() {
    return {
      schema: [
        { name: 'entity', required: true, selector: { entity: { domain: 'sensor', integration: 'cyclist' } } },
        { name: 'show_editor', selector: { boolean: {} } }
      ]
    };
  }

  getCardSize() {
    return 4;
  }

  _ensureRoot() {
    if (this.shadowRoot) return;
    this.attachShadow({ mode: 'open' });
  }

  _normalizeISO(value) {
    const m = String(value || '').trim().match(/^(\d{4})-(\d{2})-(\d{2})$/);
    if (!m) return null;
    return `${m[1]}-${m[2]}-${m[3]}`;
  }

  _parseISO(iso) {
    const n = this._normalizeISO(iso);
    if (!n) return null;
    const [y, m, d] = n.split('-').map((x) => Number(x));
    const dt = new Date(y, m - 1, d, 12, 0, 0, 0);
    return Number.isNaN(dt.getTime()) ? null : dt;
  }

  _isoFromDate(dt) {
    if (!(dt instanceof Date) || Number.isNaN(dt.getTime())) return '';
    const y = dt.getFullYear();
    const m = String(dt.getMonth() + 1).padStart(2, '0');
    const d = String(dt.getDate()).padStart(2, '0');
    return `${y}-${m}-${d}`;
  }

  _dayDiff(aIso, bIso) {
    const a = this._parseISO(aIso);
    const b = this._parseISO(bIso);
    if (!a || !b) return 0;
    return Math.round((a.getTime() - b.getTime()) / 86400000);
  }

  _monthDays(dt) {
    return new Date(dt.getFullYear(), dt.getMonth() + 1, 0).getDate();
  }

  _addDays(iso, days) {
    const dt = this._parseISO(iso);
    dt.setDate(dt.getDate() + days);
    return this._isoFromDate(dt);
  }

  // Logged starts come from the period_starts attribute. Later cycles are
  // projected with the cycle length the integration uses (fixed or learned),
  // and the fertile window uses Cyclist's calendar method (cycle days L-18
  // to L-11).
  _buildModel() {
    const stateObj = this._hass?.states?.[this._config.entity];
    const attrs = stateObj?.attributes || {};
    const todayIso = this._isoFromDate(new Date());
    const cycleDay = Number(stateObj?.state);
    const cycleLength = Math.max(1, Number(attrs.cycle_length || 28));
    const periodDuration = Math.max(1, Math.min(14, Number(attrs.period_duration || 5)));
    const starts = Array.isArray(attrs.period_starts) ? attrs.period_starts.map((x) => this._normalizeISO(x)).filter(Boolean) : [];
    const lastStart = Number.isFinite(cycleDay) && cycleDay >= 1 ? this._addDays(todayIso, -(cycleDay - 1)) : null;
    const confirmedSet = new Set(starts);
    const predicted = lastStart ? this._addDays(lastStart, cycleLength) : null;
    const periodSet = new Set();
    const predictedSet = new Set();
    const fertileSet = new Set();
    for (const start of starts) {
      for (let d = 0; d < periodDuration; d++) periodSet.add(this._addDays(start, d));
    }
    if (lastStart) {
      for (let k = 0; k <= 3; k++) {
        const start = this._addDays(lastStart, k * cycleLength);
        for (let d = 0; d < periodDuration; d++) (k === 0 ? periodSet : predictedSet).add(this._addDays(start, d));
        for (let d = cycleLength - 19; d <= cycleLength - 12; d++) if (d >= 0) fertileSet.add(this._addDays(start, d));
      }
    }
    const daysUntil = predicted ? this._dayDiff(predicted, todayIso) : null;
    let state = 'neutral';
    if (periodSet.has(todayIso)) state = 'period';
    else if (fertileSet.has(todayIso)) state = 'fertile';
    else if (daysUntil !== null && daysUntil >= 0 && daysUntil <= 3) state = 'pms';

    const viewDate = this._viewDate || new Date();
    const daysInMonth = this._monthDays(viewDate);
    const series = [];
    for (let day = 1; day <= daysInMonth; day++) {
      const dt = new Date(viewDate.getFullYear(), viewDate.getMonth(), day, 12, 0, 0, 0);
      const iso = this._isoFromDate(dt);
      series.push({
        day,
        iso,
        confirmed: confirmedSet.has(iso),
        period: periodSet.has(iso),
        predicted: predictedSet.has(iso),
        fertile: fertileSet.has(iso)
      });
    }

    return {
      stateObj,
      state,
      lastStart,
      confirmedSet,
      predicted,
      daysUntil,
      periodDuration,
      daysInMonth,
      series,
      todayIso
    };
  }

  _stateBg(state) {
    const tint = { period: 'rgba(236,72,153,.14)', fertile: 'rgba(250,204,21,.12)', pms: 'rgba(236,72,153,.07)' }[state] || 'transparent';
    return `linear-gradient(135deg, ${tint}, transparent), var(--ha-card-background, var(--card-background-color, #fff))`;
  }

  _polar(cx, cy, r, deg) {
    const a = deg * Math.PI / 180;
    return { x: cx + Math.cos(a) * r, y: cy + Math.sin(a) * r };
  }

  _arcPath(cx, cy, r, startDeg, endDeg) {
    const s = this._polar(cx, cy, r, startDeg);
    const e = this._polar(cx, cy, r, endDeg);
    const span = ((endDeg - startDeg) % 360 + 360) % 360;
    const largeArc = span > 180 ? 1 : 0;
    return `M ${s.x.toFixed(1)} ${s.y.toFixed(1)} A ${r.toFixed(1)} ${r.toFixed(1)} 0 ${largeArc} 1 ${e.x.toFixed(1)} ${e.y.toFixed(1)}`;
  }

  _renderGauge(model) {
    const cx = 210;
    const cy = 210;
    const rInner = 126;
    const baseTick = 4.2;
    const extraBar = 26;
    const total = model.daysInMonth || 30;
    const gaugeWidth = Number(this._lastCardWidth || 0);
    let labelStep = 1;
    if (gaugeWidth > 0 && gaugeWidth < 320) labelStep = 5;
    else if (gaugeWidth > 0 && gaugeWidth < 380) labelStep = 3;
    else if (gaugeWidth > 0 && gaugeWidth < 480) labelStep = 2;
    const now = new Date();
    const inViewMonth = now.getFullYear() === this._viewDate.getFullYear() && now.getMonth() === this._viewDate.getMonth();
    const dayNow = now.getDate();
    const handAngle = -90 + ((((dayNow - 1) + now.getHours() / 24) / total) * 360);

    const baseTicks = model.series.map((_, i) => {
      const angle = -90 + ((i / total) * 360);
      return `<g transform="translate(${cx} ${cy}) rotate(${angle + 90})"><rect x="-1.3" y="-${(rInner + baseTick).toFixed(1)}" width="2.6" height="${baseTick.toFixed(1)}" rx="1.2" fill="rgba(236,72,153,.38)"></rect></g>`;
    }).join('');

    const dayLabels = model.series.map((step, i) => {
      const isFirst = step.day === 1;
      const isLast = step.day === total;
      if (!isFirst && !isLast && (step.day % labelStep !== 0)) return '';
      const angle = -90 + ((i / total) * 360);
      const pos = this._polar(cx, cy, 178, angle);
      return `<text x="${pos.x.toFixed(1)}" y="${pos.y.toFixed(1)}" class="day-label" font-size="10" text-anchor="middle" dominant-baseline="middle">${step.day}</text>`;
    }).join('');

    const confirmedBars = model.series.map((step, i) => {
      if (!step.confirmed) return '';
      const angle = -90 + ((i / total) * 360);
      const len = extraBar;
      return `<g transform="translate(${cx} ${cy}) rotate(${angle + 90})"><rect x="-2.1" y="-${(rInner + baseTick + len).toFixed(1)}" width="4.2" height="${len.toFixed(1)}" rx="1.8" fill="#be123c" fill-opacity="0.78"></rect></g>`;
    }).join('');

    const fertileBars = model.series.map((step) => {
      if (!step.fertile) return '';
      const day = step.day;
      const startAngle = -90 + ((((day - 1) + 0.08) / total) * 360);
      const endAngle = -90 + ((((day - 0.08) / total) * 360));
      const dPath = this._arcPath(cx, cy, rInner + extraBar * 0.46, startAngle, endAngle);
      return `<path d="${dPath}" fill="none" stroke="#facc15" stroke-width="6" stroke-linecap="round" stroke-opacity=".62"></path>`;
    }).join('');

    const dayArc = (day, radius, inset) => this._arcPath(cx, cy, radius, -90 + ((((day - 1) + inset) / total) * 360), -90 + ((((day - inset) / total) * 360)));
    const periodBars = model.series.map((step) => {
      if (!step.period && !step.predicted) return '';
      const alpha = step.period ? 0.60 : 0.38;
      const sw = step.period ? 8.6 : 7.2;
      return `<path d="${dayArc(step.day, rInner + extraBar * 0.74, 0.06)}" fill="none" stroke="#be123c" stroke-width="${sw}" stroke-linecap="round" stroke-opacity="${alpha}"></path>`;
    }).join('');

    let predictedMarker = '';
    const predictedDt = this._parseISO(model.predicted);
    if (predictedDt && predictedDt.getFullYear() === this._viewDate.getFullYear() && predictedDt.getMonth() === this._viewDate.getMonth()) {
      const angle = -90 + ((((predictedDt.getDate() - 1) + 0.5) / total) * 360);
      const pos = this._polar(cx, cy, rInner + extraBar + 3, angle);
      predictedMarker = `<circle cx="${pos.x.toFixed(1)}" cy="${pos.y.toFixed(1)}" r="5.5" fill="#be123c" class="marker" stroke-width="2"></circle>`;
    }

    const handA = this._polar(cx, cy, rInner - 2, handAngle);
    const handB = this._polar(cx, cy, rInner + extraBar - 2, handAngle);
    const monthLabel = new Intl.DateTimeFormat(this._hass?.locale?.language || 'en', { month: 'long' }).format(this._viewDate);

    return `
      <svg class="gauge" viewBox="0 0 420 420" role="img" aria-label="Cycle gauge">
        <text x="${cx}" y="44" class="month">${monthLabel}</text>
        ${dayLabels}
        ${baseTicks}
        ${fertileBars}
        ${periodBars}
        ${confirmedBars}
        ${predictedMarker}
        ${inViewMonth ? '' : '<!--'}<line x1="${handA.x.toFixed(1)}" y1="${handA.y.toFixed(1)}" x2="${handB.x.toFixed(1)}" y2="${handB.y.toFixed(1)}" stroke="#be123c" stroke-width="1.9" stroke-linecap="round"></line>${inViewMonth ? '' : '-->'}
        <circle cx="${cx}" cy="${cy}" r="106" fill="none" stroke="rgba(236,72,153,.22)" stroke-width="1"></circle>
      </svg>
    `;
  }

  _calendarGrid(model) {
    const y = this._viewDate.getFullYear();
    const m = this._viewDate.getMonth();
    const first = new Date(y, m, 1, 12, 0, 0, 0);
    const count = new Date(y, m + 1, 0).getDate();
    const firstDowMon0 = (first.getDay() + 6) % 7;
    const totalCells = Math.ceil((firstDowMon0 + count) / 7) * 7;
    const fmt = new Intl.DateTimeFormat(this._hass?.locale?.language || 'en', { weekday: 'short' });
    // 2024-01-01 was a Monday.
    const dows = Array.from({ length: 7 }, (_, i) => fmt.format(new Date(2024, 0, 1 + i, 12)));

    const items = [];
    dows.forEach((d) => items.push(`<div class="dow">${d}</div>`));

    for (let i = 0; i < totalCells; i++) {
      const day = i - firstDowMon0 + 1;
      const valid = day >= 1 && day <= count;
      if (!valid) {
        items.push('<button class="day other" disabled></button>');
        continue;
      }
      const iso = this._isoFromDate(new Date(y, m, day, 12, 0, 0, 0));
      const active = model.confirmedSet.has(iso);
      const today = iso === model.todayIso;
      const future = this._dayDiff(iso, model.todayIso) > 0;
      items.push(`<button class="day ${active ? 'active' : ''} ${today ? 'today' : ''}" data-iso="${iso}" ${future ? 'disabled' : ''}>${day}</button>`);
    }
    return items.join('');
  }

  // A tap adds a period start, or removes one that is already logged.
  async _setPeriodStart(iso) {
    const remove = this._buildModel().confirmedSet.has(iso);
    if (!window.confirm(remove ? `Remove the period start on ${iso}?` : `Log period start on ${iso}?`)) return;
    // Send the card entity's own entry so only this person is updated.
    const reg = await this._hass.callWS({ type: 'config/entity_registry/get', entity_id: this._config.entity });
    await this._hass.callService('cyclist', remove ? 'remove_period_start' : 'log_period_start', { date: iso, config_entry_id: reg.config_entry_id });
  }

  _attachHandlers() {
    this.shadowRoot.querySelector('[data-nav="prev"]')?.addEventListener('click', () => {
      this._viewDate = new Date(this._viewDate.getFullYear(), this._viewDate.getMonth() - 1, 1);
      this._render();
    });
    this.shadowRoot.querySelector('[data-nav="next"]')?.addEventListener('click', () => {
      this._viewDate = new Date(this._viewDate.getFullYear(), this._viewDate.getMonth() + 1, 1);
      this._render();
    });
    this.shadowRoot.querySelector('[data-action="toggle-editor"]')?.addEventListener('click', () => {
      this._editorOpen = !this._editorOpen;
      this._render();
    });

    this.shadowRoot.querySelectorAll('.day[data-iso]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const iso = btn.getAttribute('data-iso');
        if (!iso) return;
        await this._setPeriodStart(iso);
      });
    });
  }

  _render() {
    this._ensureRoot();
    if (!this._config || !this._hass) return;

    const model = this._buildModel();
    this._lastCardWidth = this.getBoundingClientRect()?.width || 0;
    const locale = this._hass?.locale?.language || 'en';
    const monthYear = new Intl.DateTimeFormat(locale, { month: 'long', year: 'numeric' }).format(this._viewDate);
    const countdown = Number.isFinite(model.daysUntil) ? `${model.daysUntil} days` : '-- days';

    this.shadowRoot.innerHTML = `
      <style>
        ha-card {
          border-radius: 16px;
          border: 1px solid rgba(190,24,93,.20);
          background: ${this._stateBg(model.state)};
          color: var(--primary-text-color, #4a044e);
          padding: 10px;
          overflow: hidden;
        }
        .wrap { display: grid; gap: 10px; }
        .gauge-wrap { position: relative; max-width: 420px; width: 100%; aspect-ratio: 1/1; margin: 0 auto; }
        .gauge { width: 100%; height: 100%; display: block; }
        .month { font-size: 12px; fill: var(--secondary-text-color, rgba(131,24,67,.72)); font-weight: 700; letter-spacing: .02em; text-anchor: middle; dominant-baseline: middle; }
        .center { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; pointer-events: none; }
        .countdown { pointer-events: auto; border-radius: 999px; border: 1px solid rgba(190,24,93,.30); padding: 4px 10px; background: var(--secondary-background-color, rgba(255,255,255,.44)); cursor: pointer; font-size: 1.05rem; font-weight: 700; color: var(--primary-text-color, #831843); }
        .day-label { fill: var(--secondary-text-color, rgba(131,24,67,.68)); }
        .marker { stroke: var(--ha-card-background, var(--card-background-color, #ffe4e6)); }
        .toolbar { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
        .title { font-weight: 700; }
        .nav { display: inline-flex; gap: 6px; }
        .btn { border: 1px solid rgba(190,24,93,.30); border-radius: 8px; background: var(--secondary-background-color, #fff); color: var(--primary-text-color, #831843); padding: 4px 8px; cursor: pointer; }
        .editor { display: ${this._editorOpen ? 'grid' : 'none'}; gap: 8px; }
        .grid { display: grid; grid-template-columns: repeat(7, 1fr); gap: 4px; }
        .dow { text-align: center; font-size: 12px; opacity: .75; }
        .day { min-height: 32px; border: 1px solid rgba(190,24,93,.25); border-radius: 8px; background: var(--secondary-background-color, #fff); color: var(--primary-text-color, #6b1b4a); cursor: pointer; }
        .day.active { background: #be123c; color: #fff; border-color: #be123c; }
        .day.today { outline: 2px solid rgba(236,72,153,.55); }
        .day.other, .day:disabled { opacity: .3; cursor: default; }
        
      </style>
      <ha-card>
        <div class="wrap">
          <div class="gauge-wrap">
            ${this._renderGauge(model)}
            <div class="center"><button class="countdown" data-action="toggle-editor">${countdown}</button></div>
          </div>
          ${this._config.show_editor ? `
          <div class="editor">
            <div class="toolbar">
              <div class="title">${monthYear}</div>
              <div class="nav">
                <button class="btn" data-nav="prev">\u25C0</button>
                <button class="btn" data-nav="next">\u25B6</button>
              </div>
            </div>
            <div class="grid">${this._calendarGrid(model)}</div>
          </div>` : ''}
        </div>
      </ha-card>
    `;

    this._attachHandlers();
  }
}

if (!customElements.get('cyclist-card')) customElements.define('cyclist-card', CyclistCard);

window.customCards = window.customCards || [];
window.customCards.push({
  type: 'cyclist-card',
  name: 'Cyclist Card',
  description: 'Cycle gauge for a Cyclist entry; tap a day to log or remove a period start.'
});
