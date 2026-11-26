(function () {
  const { ref, computed, onMounted, watch } = Vue;
  const C = window.LC;

  C.AnalyticsPage = {
    components: { StatCard: C.StatCard, ChartView: C.ChartView, Heatmap: C.Heatmap, MasteryPips: C.MasteryPips,
                  LoadingState: C.LoadingState, ErrorState: C.ErrorState, EmptyState: C.EmptyState },
    props: { settings: Object, route: Object },
    setup() {
      const range = ref('week'), a = ref(null), act = ref(null), error = ref('');
      async function load() {
        error.value = '';
        try {
          const [x, y] = await Promise.all([API.get('/api/analytics', { range: range.value }), API.get('/api/activity', { days: 182 })]);
          a.value = x; act.value = y;
        } catch (e) { error.value = e.message; }
      }
      watch(range, load);
      onMounted(load);
      const series = computed(() => a.value ? {
        labels: a.value.series.map(s => range.value === 'week' ? LU.fmtDay(s.date) : LU.fmtShortDay(s.date)),
        answers: [
          { label: 'Correct', data: a.value.series.map(s => s.correct), colorVar: '--c-correct' },
          { label: 'Incorrect', data: a.value.series.map(s => s.incorrect), colorVar: '--c-incorrect' },
        ],
        accuracy: [{ label: 'Accuracy', data: a.value.series.map(s => s.accuracy), colorVar: '--c-correct' }],
        anyInRange: a.value.series.some(s => s.total > 0),
      } : null);
      const dist = computed(() => a.value ? {
        labels: a.value.distribution.map(d => 'L' + d.level),
        datasets: [{ label: 'Words', data: a.value.distribution.map(d => d.count), colorVar: '--c-correct' }],
      } : null);
      const activeDays = computed(() => act.value ? act.value.filter(d => d.count > 0).length : 0);
      return { range, a, act, error, load, series, dist, activeDays, LU };
    },
    template: `<section aria-labelledby="an-h">
      <div class="page-head"><div><h1 id="an-h">Progress &amp; Analytics</h1><p>Computed from your logged answers — nothing estimated.</p></div>
        <div class="seg" role="group" aria-label="Time range">
          <button :aria-pressed="range === 'week'" @click="range = 'week'">Week</button>
          <button :aria-pressed="range === 'month'" @click="range = 'month'">Month</button>
        </div>
      </div>
      <div v-if="error" class="card-x"><ErrorState :message="error" @retry="load"/></div>
      <div v-else-if="!a" class="grid grid-4"><div class="card-x" v-for="i in 4" :key="i"><LoadingState :lines="2"/></div></div>
      <template v-else>
        <div class="grid grid-4 mb-4">
          <StatCard label="Library mastered" :value="LU.pct(a.mastery_pct)" icon="bi-patch-check" tone="success" :hint="a.library.mastered + ' of ' + a.library.total + ' words'"/>
          <StatCard label="Accuracy (all time)" :value="LU.pct(a.all_time.accuracy)" icon="bi-bullseye" :hint="a.all_time.total + ' answers logged'"/>
          <StatCard :label="'Answers this ' + range" :value="a.in_range.total" icon="bi-pencil-square" tone="violet" :hint="a.in_range.correct + ' correct · ' + a.in_range.incorrect + ' incorrect'"/>
          <StatCard label="Review completion" :value="LU.pct(a.review_completion.pct)" icon="bi-arrow-repeat" tone="warning"
            :hint="a.review_completion.reviewed_words + ' reviewed · ' + a.review_completion.due_now + ' still due'"/>
        </div>

        <div class="card-x mb-4" v-if="!a.enough_data">
          <EmptyState icon="bi-graph-up" title="Not enough data yet" text="Answer a few questions in Learn or Review and your charts will fill in here."/>
        </div>

        <div class="grid grid-2 mb-4">
          <div class="card-x">
            <h2 class="card-title">Answers per day <span class="sub">{{ range === 'week' ? 'last 7 days' : 'last 30 days' }}</span></h2>
            <ChartView v-if="series.anyInRange" :labels="series.labels" :datasets="series.answers" stacked aria-label="Correct and incorrect answers per day"/>
            <EmptyState v-else icon="bi-bar-chart" title="Not enough data yet" :text="'No answers in the last ' + (range === 'week' ? '7' : '30') + ' days.'"/>
          </div>
          <div class="card-x">
            <h2 class="card-title">Daily accuracy <span class="sub">days with answers</span></h2>
            <ChartView v-if="series.anyInRange" type="line" :labels="series.labels" :datasets="series.accuracy" :y-max="100" y-suffix="%" aria-label="Accuracy per day"/>
            <EmptyState v-else icon="bi-graph-up" title="Not enough data yet" text="Accuracy appears once you answer questions."/>
          </div>
        </div>

        <div class="grid grid-main mb-4">
          <div class="card-x">
            <h2 class="card-title">Daily activity <span class="sub">last 26 weeks · {{ activeDays }} active days</span></h2>
            <Heatmap :days="act"/>
          </div>
          <div class="card-x">
            <h2 class="card-title">Mastery distribution <span class="sub">levels 0–10</span></h2>
            <ChartView :labels="dist.labels" :datasets="dist.datasets" aria-label="Number of words at each mastery level"/>
          </div>
        </div>

        <div class="grid grid-2">
          <div class="card-x">
            <h2 class="card-title">Most difficult words <span class="sub">by incorrect answers</span></h2>
            <div v-if="a.difficult_words.length" class="table-scroll"><table class="table-x">
              <thead><tr><th scope="col">Word</th><th scope="col">Wrong</th><th scope="col">Accuracy</th><th scope="col">Mastery</th></tr></thead>
              <tbody><tr v-for="w in a.difficult_words" :key="w.id"><td><b>{{ w.english }}</b> <span class="zh muted">{{ w.chinese }}</span></td>
                <td>{{ w.incorrect }}</td><td>{{ LU.pct(w.accuracy) }}</td><td><MasteryPips :level="w.mastery_level"/></td></tr></tbody>
            </table></div>
            <EmptyState v-else compact icon="bi-emoji-smile" text="Not enough data yet — no incorrect answers logged."/>
          </div>
          <div class="card-x">
            <h2 class="card-title">Most improved <span class="sub">mastery gained this {{ range }}</span></h2>
            <div v-if="a.improved_words.length" class="table-scroll"><table class="table-x">
              <thead><tr><th scope="col">Word</th><th scope="col">Gain</th><th scope="col">Answers</th><th scope="col">Mastery</th></tr></thead>
              <tbody><tr v-for="w in a.improved_words" :key="w.id"><td><b>{{ w.english }}</b> <span class="zh muted">{{ w.chinese }}</span></td>
                <td style="color:var(--success);font-weight:700">+{{ w.gain }}</td><td>{{ w.attempts }}</td><td><MasteryPips :level="w.mastery_level"/></td></tr></tbody>
            </table></div>
            <EmptyState v-else compact icon="bi-graph-up-arrow" :text="'Not enough data yet — no mastery gained this ' + range + '.'"/>
          </div>
        </div>
      </template>
    </section>`,
  };
})();
