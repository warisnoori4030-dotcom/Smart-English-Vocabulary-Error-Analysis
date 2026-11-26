(function () {
  const { ref, computed, onMounted } = Vue;
  const C = window.LC;

  C.DashboardPage = {
    components: { StatCard: C.StatCard, ProgressRing: C.ProgressRing, ChartView: C.ChartView, ResultChip: C.ResultChip,
                  LoadingState: C.LoadingState, ErrorState: C.ErrorState, EmptyState: C.EmptyState },
    props: { settings: Object, route: Object },
    emits: ['navigate', 'settings-changed'],
    setup(props, { emit }) {
      const d = ref(null), error = ref(''), loading = ref(true), savingGoal = ref(false);
      async function load() {
        loading.value = true; error.value = '';
        try { d.value = await API.get('/api/dashboard'); } catch (e) { error.value = e.message; }
        loading.value = false;
      }
      async function setGoal(g) {
        if (g === d.value.daily_goal) return;
        savingGoal.value = true;
        try {
          const s = await API.put('/api/settings', { daily_goal: g });
          emit('settings-changed', s);
          d.value.daily_goal = g;
          d.value.goal_progress = Math.min(d.value.today.total, g);
        } catch (e) { LU.toast('Could not save goal', { text: e.message, type: 'error' }); }
        savingGoal.value = false;
      }
      const greeting = computed(() => {
        const h = new Date().getHours();
        return h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening';
      });
      const weekly = computed(() => d.value ? {
        labels: d.value.weekly.map(x => LU.fmtDay(x.date)),
        datasets: [
          { label: 'Correct', data: d.value.weekly.map(x => x.correct), colorVar: '--c-correct' },
          { label: 'Incorrect', data: d.value.weekly.map(x => x.incorrect), colorVar: '--c-incorrect' },
        ],
        any: d.value.weekly.some(x => x.total > 0),
      } : null);
      function act() {
        const a = d.value.recommendation.action;
        if (a === 'review') emit('navigate', 'review');
        else if (a === 'learn') emit('navigate', 'learn');
        else if (a === 'mistakes') emit('navigate', 'mistakes');
        else if (a === 'practice') emit('navigate', 'learn', { practice: 1 });
        else if (a === 'library') emit('navigate', 'library');
      }
      onMounted(load);
      return { d, error, loading, load, setGoal, savingGoal, greeting, weekly, act, LU, goals: [10, 20, 30, 50] };
    },
    template: `<section aria-labelledby="dash-h">
      <div class="page-head"><div>
        <h1 id="dash-h">{{ greeting }}<span v-if="d && d.user_name">, {{ d.user_name }}</span></h1>
        <p>Here's where your vocabulary stands today.</p></div>
        <button class="btn-x btn-primary-x" @click="$emit('navigate', 'learn')"><i class="bi bi-play-fill"></i> Start learning</button>
      </div>

      <div v-if="loading && !d" class="grid grid-4"><div class="card-x" v-for="i in 4" :key="i"><LoadingState :lines="3"/></div></div>
      <div v-else-if="error" class="card-x"><ErrorState :message="error" @retry="load"/></div>
      <template v-else>
        <div class="callout mb-4" v-if="d.recommendation.action !== 'none'">
          <i class="bi bi-compass" aria-hidden="true"></i>
          <div class="grow">{{ d.recommendation.text }}</div>
          <button class="btn-x btn-primary-x btn-sm-x" @click="act">Go <i class="bi bi-arrow-right"></i></button>
        </div>
        <div class="callout mb-4 tone-success" v-else style="background:var(--success-soft);color:var(--success)">
          <i class="bi bi-check2-circle" aria-hidden="true"></i><div class="grow">{{ d.recommendation.text }}</div></div>

        <div class="grid grid-4 mb-4">
          <StatCard label="Total words" :value="d.library.total" icon="bi-collection" :hint="d.library.new + ' not started'"/>
          <StatCard label="Mastered" :value="d.library.mastered" icon="bi-patch-check" tone="success" :hint="LU.pct(d.library.progress) + ' of library'"/>
          <StatCard label="Remaining" :value="d.library.remaining" icon="bi-hourglass-split" tone="violet" hint="below mastery level 5"/>
          <StatCard label="Mistakes logged" :value="d.library.mistakes" icon="bi-journal-x" tone="danger" :hint="d.repeated_mistake_words + ' repeated words'"/>
        </div>

        <div class="grid grid-main mb-4">
          <div class="card-x">
            <h2 class="card-title">This week <span class="sub">answers per day</span></h2>
            <ChartView v-if="weekly.any" :labels="weekly.labels" :datasets="weekly.datasets" stacked aria-label="Correct and incorrect answers per day this week"/>
            <EmptyState v-else icon="bi-bar-chart" title="No answers this week yet" text="Your daily answers will appear here once you start practising."/>
          </div>
          <div class="card-x">
            <h2 class="card-title">Daily goal</h2>
            <div class="d-flex flex-column align-items-center gap-3">
              <ProgressRing :value="d.today.total" :max="d.daily_goal" :label="d.today.total + '/' + d.daily_goal" sub="answers today"/>
              <div class="seg" role="group" aria-label="Daily goal">
                <button v-for="g in goals" :key="g" :aria-pressed="d.daily_goal === g" @click="setGoal(g)" :disabled="savingGoal">{{ g }}</button>
              </div>
              <div class="w-100 grid grid-2" style="gap:8px">
                <div class="stat"><div class="label"><i class="bi bi-fire" style="color:var(--warning)"></i> Streak</div><div class="value" style="font-size:22px">{{ LU.plural(d.streak.current, 'day') }}</div><div class="hint">best {{ d.streak.longest }}</div></div>
                <div class="stat"><div class="label"><i class="bi bi-bullseye"></i> Accuracy</div><div class="value" style="font-size:22px">{{ LU.pct(d.accuracy) }}</div><div class="hint">{{ d.answers }} logged answers</div></div>
              </div>
            </div>
          </div>
        </div>

        <div class="grid grid-3">
          <div class="card-x">
            <h2 class="card-title">Today</h2>
            <ul class="list">
              <li class="d-flex justify-content-between"><span class="text-2">Answers</span><b>{{ d.today.total }}</b></li>
              <li class="d-flex justify-content-between"><span class="text-2">Correct</span><b>{{ d.today.correct }}</b></li>
              <li class="d-flex justify-content-between"><span class="text-2">Accuracy</span><b>{{ LU.pct(d.today.accuracy) }}</b></li>
              <li class="d-flex justify-content-between"><span class="text-2">New words tried</span><b>{{ d.today.new_words }}</b></li>
              <li class="d-flex justify-content-between"><span class="text-2">Newly mastered</span><b>{{ d.today.newly_mastered }}</b></li>
            </ul>
          </div>
          <div class="card-x">
            <h2 class="card-title">Review queue</h2>
            <ul class="list">
              <li class="d-flex justify-content-between"><span class="text-2">Due now</span><b>{{ d.due.due_now }}</b></li>
              <li class="d-flex justify-content-between"><span class="text-2">Overdue (before today)</span><b :style="d.due.overdue ? 'color:var(--warning)' : ''">{{ d.due.overdue }}</b></li>
              <li class="d-flex justify-content-between"><span class="text-2">Due by end of today</span><b>{{ d.due.due_today }}</b></li>
              <li class="d-flex justify-content-between"><span class="text-2">Reviewed today</span><b>{{ d.due.completed_today }}</b></li>
              <li class="d-flex justify-content-between"><span class="text-2">Next review</span><b>{{ d.due.next_due_at ? LU.relTime(d.due.next_due_at) : '—' }}</b></li>
            </ul>
            <button class="btn-x btn-secondary-x w-100 mt-3" @click="$emit('navigate', 'review')" :disabled="!d.due.due_now">Start review</button>
          </div>
          <div class="card-x">
            <h2 class="card-title">Recent activity</h2>
            <ul class="list" v-if="d.recent.length">
              <li v-for="r in d.recent" :key="r.id" class="d-flex justify-content-between gap-2 align-items-center">
                <div class="truncate"><b>{{ r.english }}</b> <span class="muted zh">{{ r.chinese }}</span>
                  <div class="small muted">{{ LU.relTime(r.created_at_iso) }}</div></div>
                <ResultChip :result="r.result"/>
              </li>
            </ul>
            <EmptyState v-else compact icon="bi-clock-history" text="No answers logged yet."/>
          </div>
        </div>
      </template>
    </section>`,
  };
})();
