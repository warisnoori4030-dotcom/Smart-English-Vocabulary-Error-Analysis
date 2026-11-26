/* Reusable UI components. Registered globally by app.js. */
(function () {
  const { ref, onMounted, onBeforeUnmount, watch, nextTick, computed } = Vue;
  const C = (window.LC = window.LC || {});

  C.LoadingState = {
    props: { lines: { type: Number, default: 3 }, label: { type: String, default: 'Loading' } },
    template: `<div role="status" :aria-label="label" class="stack" style="gap:10px">
      <div v-for="i in lines" :key="i" class="skeleton" :style="{height: i === 1 ? '22px' : '14px', width: (100 - i * 12) + '%'}"></div>
      <span class="sr-only">{{ label }}…</span></div>`,
  };

  C.ErrorState = {
    props: { message: String },
    emits: ['retry'],
    template: `<div class="state state-error" role="alert">
      <i class="bi bi-exclamation-octagon" aria-hidden="true"></i>
      <div class="state-title">Something went wrong</div>
      <div>{{ message || 'Could not load data.' }}</div>
      <button class="btn-x btn-secondary-x btn-sm-x mt-2" @click="$emit('retry')"><i class="bi bi-arrow-clockwise"></i> Try again</button>
    </div>`,
  };

  C.EmptyState = {
    props: { icon: { type: String, default: 'bi-inbox' }, title: String, text: String, compact: Boolean },
    template: `<div class="state" :class="{compact}">
      <i class="bi" :class="icon" aria-hidden="true"></i>
      <div class="state-title" v-if="title">{{ title }}</div>
      <div v-if="text">{{ text }}</div>
      <slot></slot>
    </div>`,
  };

  C.StatCard = {
    props: { label: String, value: [String, Number], hint: String, icon: String, tone: { type: String, default: 'primary' } },
    template: `<div class="card-x tight stat">
      <div v-if="icon" class="stat-icon" :class="'tone-' + tone" aria-hidden="true"><i class="bi" :class="icon"></i></div>
      <div class="label">{{ label }}</div>
      <div class="value">{{ value }}</div>
      <div class="hint" v-if="hint">{{ hint }}</div>
    </div>`,
  };

  C.ResultChip = {
    props: { result: String },
    computed: { meta() { return LU.RESULT_META[this.result] || { label: this.result, icon: 'bi-dot' }; } },
    template: `<span class="chip result-chip" :class="result"><i class="bi" :class="meta.icon" aria-hidden="true"></i>{{ meta.label }}</span>`,
  };

  C.MasteryPips = {
    props: { level: { type: Number, default: 0 } },
    template: `<span class="mastery-pips" role="img" :aria-label="'Mastery ' + level + ' of 10'" :title="'Mastery ' + level + '/10'">
      <i v-for="n in 10" :key="n" :class="{on: n <= level, m: level >= 5}"></i></span>`,
  };

  C.ProgressRing = {
    props: { value: Number, max: Number, size: { type: Number, default: 132 }, label: String, sub: String },
    computed: {
      r() { return (this.size - 14) / 2; },
      circ() { return 2 * Math.PI * this.r; },
      frac() { return this.max ? Math.min(1, (this.value || 0) / this.max) : 0; },
    },
    template: `<div class="ring" role="img" :aria-label="(label || value) + ' ' + (sub || '')">
      <svg :width="size" :height="size" aria-hidden="true">
        <circle :cx="size/2" :cy="size/2" :r="r" fill="none" stroke="var(--surface-3)" stroke-width="12"/>
        <circle :cx="size/2" :cy="size/2" :r="r" fill="none" :stroke="frac >= 1 ? 'var(--success)' : 'var(--primary)'" stroke-width="12"
          stroke-linecap="round" :stroke-dasharray="circ" :stroke-dashoffset="circ * (1 - frac)" style="transition: stroke-dashoffset .5s"/>
      </svg>
      <div class="ring-label"><b>{{ label }}</b><span>{{ sub }}</span></div>
    </div>`,
  };

  C.ToastStack = {
    setup() { return { toasts: LU.toasts, dismiss: LU.dismissToast }; },
    template: `<div class="toasts" aria-live="polite" aria-atomic="false">
      <div v-for="t in toasts.items" :key="t.id" class="toast-x" :class="t.type" role="status">
        <i class="bi" :class="t.icon || ({success:'bi-check-circle', error:'bi-exclamation-triangle', warning:'bi-bell'}[t.type] || 'bi-info-circle')" aria-hidden="true"></i>
        <div class="flex-grow-1"><div class="t">{{ t.title }}</div><div class="d" v-if="t.text">{{ t.text }}</div></div>
        <button class="icon-btn sm" @click="dismiss(t.id)" aria-label="Dismiss notification"><i class="bi bi-x"></i></button>
      </div></div>`,
  };

  C.Modal = {
    props: { title: String, wide: Boolean },
    emits: ['close'],
    setup(props, { emit }) {
      const panel = ref(null);
      let prevFocus = null;
      const focusables = () => panel.value ? [...panel.value.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')].filter(e => !e.disabled) : [];
      function onKey(e) {
        if (e.key === 'Escape') { e.stopPropagation(); emit('close'); }
        if (e.key === 'Tab') {
          const f = focusables();
          if (!f.length) return;
          if (e.shiftKey && document.activeElement === f[0]) { e.preventDefault(); f[f.length - 1].focus(); }
          else if (!e.shiftKey && document.activeElement === f[f.length - 1]) { e.preventDefault(); f[0].focus(); }
        }
      }
      onMounted(() => {
        prevFocus = document.activeElement;
        document.body.style.overflow = 'hidden';
        nextTick(() => {
          const auto = panel.value && panel.value.querySelector('[autofocus]');
          (auto || focusables()[1] || focusables()[0] || panel.value).focus();
        });
      });
      onBeforeUnmount(() => { document.body.style.overflow = ''; if (prevFocus && prevFocus.focus) prevFocus.focus(); });
      return { panel, onKey };
    },
    template: `<teleport to="body"><div class="modal-x" @mousedown.self="$emit('close')" @keydown="onKey">
      <div class="modal-panel" :class="{wide}" role="dialog" aria-modal="true" :aria-label="title" ref="panel" tabindex="-1">
        <div class="modal-head"><h2>{{ title }}</h2>
          <button class="icon-btn sm" @click="$emit('close')" aria-label="Close dialog"><i class="bi bi-x-lg"></i></button></div>
        <div class="modal-body"><slot></slot></div>
        <div class="modal-foot" v-if="$slots.footer"><slot name="footer"></slot></div>
      </div></div></teleport>`,
  };

  C.ConfirmDialog = {
    components: { Modal: C.Modal },
    props: { title: String, message: String, confirmLabel: { type: String, default: 'Confirm' }, danger: Boolean, busy: Boolean },
    emits: ['confirm', 'cancel'],
    template: `<Modal :title="title" @close="$emit('cancel')">
      <p class="mb-0 text-2">{{ message }}</p><slot></slot>
      <template #footer>
        <button class="btn-x btn-secondary-x" @click="$emit('cancel')" :disabled="busy">Cancel</button>
        <button class="btn-x" :class="danger ? 'btn-danger-x' : 'btn-primary-x'" @click="$emit('confirm')" :disabled="busy">
          <span v-if="busy" class="spinner-border spinner-border-sm" aria-hidden="true"></span>{{ confirmLabel }}</button>
      </template></Modal>`,
  };

  /* Chart.js wrapper. Colours come from CSS variables so charts follow the theme.
     datasets: [{ label, data, colorVar }]. Always offers a table view (accessibility). */
  C.ChartView = {
    props: {
      type: { type: String, default: 'bar' }, labels: Array, datasets: Array, stacked: Boolean,
      tall: Boolean, ariaLabel: String, yMax: Number, ySuffix: { type: String, default: '' },
    },
    setup(props) {
      const canvas = ref(null);
      const showTable = ref(false);
      let chart = null;
      function build() {
        if (chart) { chart.destroy(); chart = null; }
        if (!canvas.value || typeof Chart === 'undefined') return;
        const surface = LU.cssVar('--surface'), grid = LU.cssVar('--c-grid'), axis = LU.cssVar('--c-axis'), text = LU.cssVar('--text');
        const line = props.type === 'line';
        chart = new Chart(canvas.value, {
          type: props.type,
          data: {
            labels: props.labels,
            datasets: props.datasets.map(d => {
              const c = LU.cssVar(d.colorVar);
              return line ? {
                label: d.label, data: d.data, borderColor: c, backgroundColor: c, borderWidth: 2, tension: 0.3,
                pointRadius: 4, pointHoverRadius: 6, pointBorderColor: surface, pointBorderWidth: 2, spanGaps: true,
              } : {
                label: d.label, data: d.data, backgroundColor: c, borderColor: surface, borderWidth: props.stacked ? { top: 2 } : 0,
                borderSkipped: 'start', borderRadius: 4, maxBarThickness: 28,
              };
            }),
          },
          options: {
            responsive: true, maintainAspectRatio: false, animation: { duration: 300 },
            interaction: { mode: 'index', intersect: false },
            plugins: {
              legend: { display: false },
              tooltip: {
                backgroundColor: LU.cssVar('--surface'), titleColor: text, bodyColor: text, borderColor: LU.cssVar('--border'),
                borderWidth: 1, padding: 10, boxPadding: 4, usePointStyle: true,
                callbacks: { label: c => ' ' + c.dataset.label + ': ' + (c.parsed.y === null ? '—' : c.parsed.y + props.ySuffix) },
              },
            },
            scales: {
              x: { stacked: props.stacked, grid: { display: false }, border: { color: grid }, ticks: { color: axis, maxRotation: 0, autoSkip: true, autoSkipPadding: 12 } },
              y: { stacked: props.stacked, beginAtZero: true, max: props.yMax, grid: { color: grid }, border: { display: false },
                   ticks: { color: axis, precision: 0, callback: v => v + props.ySuffix } },
            },
          },
        });
      }
      const onTheme = () => build();
      onMounted(() => { build(); window.addEventListener('lingua-theme', onTheme); });
      onBeforeUnmount(() => { window.removeEventListener('lingua-theme', onTheme); if (chart) chart.destroy(); });
      watch(() => [props.labels, props.datasets], build, { deep: true });
      watch(showTable, v => { if (!v) nextTick(build); });
      return { canvas, showTable };
    },
    template: `<div>
      <div class="d-flex justify-content-between align-items-start gap-2 flex-wrap">
        <div class="chart-legend" v-if="datasets.length > 1">
          <span v-for="d in datasets" :key="d.label"><i :style="{background: 'var(' + d.colorVar + ')'}"></i>{{ d.label }}</span>
        </div><span v-else></span>
        <button class="btn-ghost btn-sm-x" style="min-height:30px;padding:2px 8px;font-size:12.5px" @click="showTable = !showTable" :aria-pressed="showTable">
          <i class="bi" :class="showTable ? 'bi-bar-chart' : 'bi-table'"></i> {{ showTable ? 'Chart' : 'Table' }}</button>
      </div>
      <div v-if="!showTable" class="chart-box" :class="{tall}"><canvas ref="canvas" role="img" :aria-label="ariaLabel"></canvas></div>
      <div v-else class="table-scroll" style="max-height:300px;overflow-y:auto">
        <table class="table-x"><caption class="sr-only">{{ ariaLabel }}</caption>
          <thead><tr><th scope="col">Label</th><th scope="col" v-for="d in datasets" :key="d.label">{{ d.label }}</th></tr></thead>
          <tbody><tr v-for="(l, i) in labels" :key="i"><td>{{ l }}</td><td v-for="d in datasets" :key="d.label">{{ d.data[i] === null ? '—' : d.data[i] + ySuffix }}</td></tr></tbody>
        </table></div>
    </div>`,
  };

  /* Activity heatmap: columns are weeks, rows are weekdays. */
  C.Heatmap = {
    props: { days: Array },
    computed: {
      cells() {
        if (!this.days || !this.days.length) return [];
        const [y, m, d] = this.days[0].date.split('-').map(Number);
        const pad = new Date(y, m - 1, d).getDay();
        const max = Math.max(1, ...this.days.map(x => x.count));
        const out = [];
        for (let i = 0; i < pad; i++) out.push({ pad: true, key: 'p' + i });
        this.days.forEach(x => {
          const lvl = x.count === 0 ? 0 : Math.min(4, Math.ceil((x.count / max) * 4));
          out.push({ key: x.date, lvl, title: LU.fmtShortDay(x.date) + ': ' + LU.plural(x.count, 'answer') });
        });
        return out;
      },
    },
    template: `<div>
      <div class="heatmap" role="img" :aria-label="'Daily activity for the last ' + (days ? days.length : 0) + ' days'">
        <div v-for="c in cells" :key="c.key" class="cell" :class="c.pad ? 'pad' : 'l' + c.lvl" :title="c.title"></div>
      </div>
      <div class="heat-legend" aria-hidden="true">Less <span class="cell" style="background:var(--heat-0)"></span><span class="cell" style="background:var(--heat-1)"></span><span class="cell" style="background:var(--heat-2)"></span><span class="cell" style="background:var(--heat-3)"></span><span class="cell" style="background:var(--heat-4)"></span> More</div>
    </div>`,
  };
})();
