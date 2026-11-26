(function () {
  const { ref, computed, onMounted, watch } = Vue;
  const C = window.LC;

  const FILTERS = [
    { id: 'all', label: 'All' },
    { id: 'spelling_error', label: 'Spelling' },
    { id: 'similar_word_confusion', label: 'Confusion' },
    { id: 'wrong_meaning', label: 'Wrong meaning' },
    { id: 'repeated', label: 'Repeated' },
  ];

  C.MistakesPage = {
    components: { StatCard: C.StatCard, ResultChip: C.ResultChip, ChartView: C.ChartView,
                  LoadingState: C.LoadingState, ErrorState: C.ErrorState, EmptyState: C.EmptyState },
    props: { settings: Object, route: Object },
    emits: ['navigate'],
    setup(props, { emit }) {
      const summary = ref(null), items = ref(null), error = ref(''), listError = ref(''), filter = ref('all');
      const shown = ref(30);
      async function loadSummary() {
        error.value = '';
        try { summary.value = await API.get('/api/mistakes/summary'); } catch (e) { error.value = e.message; }
      }
      async function loadList() {
        listError.value = ''; items.value = null; shown.value = 30;
        const params = filter.value === 'repeated' ? { repeated: 1 } : filter.value === 'all' ? {} : { type: filter.value };
        try { items.value = await API.get('/api/mistakes', params); } catch (e) { listError.value = e.message; }
      }
      watch(filter, loadList);
      onMounted(() => { loadSummary(); loadList(); });

      const trend = computed(() => summary.value ? {
        labels: summary.value.trend.map(t => LU.fmtShortDay(t.date)),
        datasets: [
          { label: 'Spelling', data: summary.value.trend.map(t => t.spelling_error), colorVar: '--c-spelling' },
          { label: 'Confusion', data: summary.value.trend.map(t => t.similar_word_confusion), colorVar: '--c-confusion' },
          { label: 'Wrong meaning', data: summary.value.trend.map(t => t.wrong_meaning), colorVar: '--c-wrong' },
        ],
        any: summary.value.trend.some(t => t.spelling_error + t.similar_word_confusion + t.wrong_meaning > 0),
      } : null);

      function practise(ids) {
        const uniq = [...new Set(ids)];
        if (!uniq.length) return;
        emit('navigate', 'learn', { ids: uniq.join(','), source: 'mistakes' });
      }
      const practiseShown = () => practise((items.value || []).map(m => m.word_id));
      return { summary, items, error, listError, filter, FILTERS, trend, practise, practiseShown, loadSummary, loadList, shown, LU };
    },
    template: `<section aria-labelledby="mis-h">
      <div class="page-head"><div><h1 id="mis-h">Error Analysis</h1><p>Every wrong answer, categorised — and what to do about it.</p></div>
        <button class="btn-x btn-primary-x" @click="practiseShown" :disabled="!items || !items.length"><i class="bi bi-bullseye"></i> Practise these words</button>
      </div>

      <div v-if="error" class="card-x mb-4"><ErrorState :message="error" @retry="loadSummary"/></div>
      <div v-else-if="!summary" class="grid grid-4 mb-4"><div class="card-x" v-for="i in 4" :key="i"><LoadingState :lines="2"/></div></div>
      <template v-else>
        <div class="grid grid-4 mb-4">
          <StatCard label="Total mistakes" :value="summary.total" icon="bi-journal-x" tone="danger"/>
          <StatCard label="Spelling" :value="summary.by_type.spelling_error" icon="bi-spellcheck" tone="warning"/>
          <StatCard label="Confusion" :value="summary.by_type.similar_word_confusion" icon="bi-shuffle" tone="violet"/>
          <StatCard label="Wrong meaning" :value="summary.by_type.wrong_meaning" icon="bi-x-octagon" tone="danger"/>
        </div>
        <div class="grid grid-main mb-4">
          <div class="card-x">
            <h2 class="card-title">Mistake trend <span class="sub">last 30 days</span></h2>
            <ChartView v-if="trend.any" :labels="trend.labels" :datasets="trend.datasets" stacked aria-label="Mistakes per day by category, last 30 days"/>
            <EmptyState v-else icon="bi-graph-down" title="No mistakes in the last 30 days" text="Mistakes you make will be charted here by category."/>
          </div>
          <div class="card-x">
            <h2 class="card-title">Most-missed words</h2>
            <ul class="list" v-if="summary.most_missed.length">
              <li v-for="w in summary.most_missed.slice(0, 6)" :key="w.id" class="d-flex justify-content-between align-items-center gap-2">
                <div class="truncate"><b>{{ w.english }}</b> <span class="zh muted">{{ w.chinese }}</span>
                  <div class="small muted">last {{ LU.relTime(w.last_at_iso) }}</div></div>
                <span class="chip" :class="w.count >= 2 ? 'tone-danger' : 'neutral'">{{ w.count }}×</span>
              </li>
            </ul>
            <EmptyState v-else compact icon="bi-emoji-smile" text="No mistakes recorded yet."/>
          </div>
        </div>
        <div class="card-x mb-4">
          <h2 class="card-title">Recommendations <span class="sub">from your repeated mistakes</span></h2>
          <ul class="list" v-if="summary.recommendations.length">
            <li v-for="(r, i) in summary.recommendations" :key="i" class="d-flex gap-3 align-items-start">
              <i class="bi bi-lightbulb" style="color:var(--warning);font-size:18px" aria-hidden="true"></i>
              <div class="flex-grow-1">{{ r.text }}</div>
              <button v-if="r.word_id" class="btn-x btn-secondary-x btn-sm-x" @click="practise([r.word_id])">Practise</button>
            </li>
          </ul>
          <EmptyState v-else compact icon="bi-lightbulb" text="Recommendations appear once you miss the same word at least twice."/>
        </div>
      </template>

      <div class="card-x">
        <div class="d-flex justify-content-between align-items-center flex-wrap gap-2 mb-3">
          <h2 class="card-title mb-0">Mistake log</h2>
          <div class="seg" role="group" aria-label="Filter mistakes">
            <button v-for="f in FILTERS" :key="f.id" :aria-pressed="filter === f.id" @click="filter = f.id">{{ f.label }}</button>
          </div>
        </div>
        <ErrorState v-if="listError" :message="listError" @retry="loadList"/>
        <LoadingState v-else-if="!items" :lines="4"/>
        <EmptyState v-else-if="!items.length" icon="bi-check2-circle" title="Nothing here" :text="filter === 'repeated' ? 'No word has been missed more than once.' : 'No mistakes match this filter.'"/>
        <template v-else>
          <ul class="list">
            <li v-for="m in items.slice(0, shown)" :key="m.id" class="mistake-item">
              <div>
                <div class="row-x mb-1"><b style="font-size:16px">{{ m.english }}</b><span class="zh text-2">{{ m.chinese }}</span>
                  <span class="chip neutral">{{ LU.modeLabel(m.mode) }}</span>
                  <span class="chip tone-danger" v-if="m.word_mistake_count >= 2">missed {{ m.word_mistake_count }}×</span></div>
                <div class="small muted mb-1">“{{ m.definition }}”</div>
                <div class="meta">
                  <span>Your answer: <b style="color:var(--danger)">{{ m.user_input }}</b></span>
                  <span>Correct: <b style="color:var(--success)">{{ m.correct_word }}</b></span>
                  <span>Similarity: <b>{{ Math.round(m.similarity * 100) }}%</b></span>
                  <span><i class="bi bi-clock" aria-hidden="true"></i> {{ LU.fmtDateTime(m.created_at_iso) }}</span>
                </div>
              </div>
              <div class="d-flex flex-column align-items-end gap-2"><ResultChip :result="m.error_type"/></div>
            </li>
          </ul>
          <div class="text-center mt-3" v-if="items.length > shown">
            <button class="btn-x btn-secondary-x" @click="shown += 30">Show more ({{ items.length - shown }} left)</button></div>
        </template>
      </div>
    </section>`,
  };
})();
