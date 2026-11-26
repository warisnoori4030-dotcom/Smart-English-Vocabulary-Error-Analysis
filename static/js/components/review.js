(function () {
  const { ref, onMounted } = Vue;
  const C = window.LC;

  C.ReviewPage = {
    components: { StatCard: C.StatCard, QuizRunner: C.QuizRunner, MasteryPips: C.MasteryPips,
                  LoadingState: C.LoadingState, ErrorState: C.ErrorState, EmptyState: C.EmptyState },
    props: { settings: Object, route: Object },
    emits: ['navigate', 'refresh-badges'],
    setup() {
      const data = ref(null), error = ref(''), started = ref(false);
      async function load() {
        error.value = '';
        try { data.value = await API.get('/api/review/due'); } catch (e) { error.value = e.message; }
      }
      onMounted(load);
      function overdueText(sec) {
        if (sec < 3600) return Math.max(1, Math.round(sec / 60)) + ' min overdue';
        if (sec < 86400) return Math.round(sec / 3600) + ' h overdue';
        return Math.round(sec / 86400) + ' d overdue';
      }
      return { data, error, started, load, overdueText, LU };
    },
    template: `<section aria-labelledby="rev-h">
      <div class="page-head"><div><h1 id="rev-h">Smart Review</h1>
        <p>Words come back just before you'd forget them — most overdue first.</p></div>
        <button v-if="started" class="btn-x btn-secondary-x" @click="started = false; load()"><i class="bi bi-arrow-left"></i> Review overview</button>
      </div>

      <div v-if="error" class="card-x"><ErrorState :message="error" @retry="load"/></div>
      <div v-else-if="!data" class="grid grid-4"><div class="card-x" v-for="i in 4" :key="i"><LoadingState :lines="2"/></div></div>
      <template v-else-if="!started">
        <div class="grid grid-4 mb-4">
          <StatCard label="Due now" :value="data.counts.due_now" icon="bi-alarm" tone="warning"/>
          <StatCard label="Overdue" :value="data.counts.overdue" icon="bi-exclamation-circle" tone="danger" hint="due before today"/>
          <StatCard label="Reviewed today" :value="data.counts.completed_today" icon="bi-check2-all" tone="success" :hint="data.counts.review_answers_today + ' review answers'"/>
          <StatCard label="Review accuracy" :value="LU.pct(data.counts.review_accuracy_today)" icon="bi-bullseye" :hint="'all time ' + LU.pct(data.counts.review_accuracy)"/>
        </div>
        <div class="card-x" v-if="data.items.length">
          <div class="d-flex justify-content-between align-items-center flex-wrap gap-3 mb-3">
            <div><h2 class="card-title mb-1">{{ LU.plural(data.counts.due_now, 'word') }} ready for review</h2>
              <div class="small muted">Answer each once. Correct answers push the next review further out.</div></div>
            <button class="btn-x btn-primary-x" @click="started = true" autofocus><i class="bi bi-play-fill"></i> Start review</button>
          </div>
          <div class="table-scroll"><table class="table-x">
            <thead><tr><th scope="col">Word</th><th scope="col">Meaning</th><th scope="col">Mastery</th><th scope="col">Due</th></tr></thead>
            <tbody><tr v-for="w in data.items.slice(0, 15)" :key="w.id">
              <td><b>{{ w.english }}</b></td><td class="zh">{{ w.chinese }}</td><td><MasteryPips :level="w.mastery_level"/></td>
              <td class="muted small">{{ overdueText(w.overdue_seconds) }}</td></tr></tbody>
          </table></div>
          <div class="small muted mt-2" v-if="data.items.length > 15">and {{ data.items.length - 15 }} more…</div>
        </div>
        <div class="card-x" v-else>
          <EmptyState icon="bi-calendar-check" title="You're all caught up"
            :text="data.counts.next_due_at ? 'Next review ' + LU.relTime(data.counts.next_due_at) + ' — ' + LU.fmtDateTime(data.counts.next_due_at) + '.' : 'No words have been reviewed yet. Learn some words first.'">
            <div class="row-x justify-content-center mt-2">
              <button class="btn-x btn-primary-x" @click="$emit('navigate', 'learn', { practice: 1 })"><i class="bi bi-lightning"></i> Practice anyway</button>
              <button class="btn-x btn-secondary-x" @click="$emit('navigate', 'learn')">Learn new words</button>
            </div>
          </EmptyState>
        </div>
      </template>
      <QuizRunner v-else kind="review" :settings="settings" @navigate="(p, q) => $emit('navigate', p, q)" @refresh-badges="$emit('refresh-badges')"/>
    </section>`,
  };
})();
