(function () {
  const { ref, computed, onMounted } = Vue;
  const C = window.LC;

  C.AchievementsPage = {
    components: { LoadingState: C.LoadingState, ErrorState: C.ErrorState },
    props: { settings: Object, route: Object },
    setup() {
      const items = ref(null), error = ref('');
      async function load() {
        error.value = '';
        try {
          const r = await API.get('/api/achievements');
          items.value = r.items;
          LU.announceAchievements(r.newly_unlocked);
        } catch (e) { error.value = e.message; }
      }
      onMounted(load);
      const unlockedCount = computed(() => items.value ? items.value.filter(i => i.unlocked).length : 0);
      return { items, error, load, unlockedCount, LU };
    },
    template: `<section aria-labelledby="ach-h">
      <div class="page-head"><div><h1 id="ach-h">Achievements</h1>
        <p v-if="items">{{ unlockedCount }} of {{ items.length }} unlocked</p><p v-else>Milestones earned from real progress.</p></div></div>
      <div v-if="error" class="card-x"><ErrorState :message="error" @retry="load"/></div>
      <div v-else-if="!items" class="grid grid-2"><div class="card-x" v-for="i in 4" :key="i"><LoadingState :lines="2"/></div></div>
      <div v-else class="grid grid-2">
        <article v-for="a in items" :key="a.code" class="card-x ach" :class="a.unlocked ? 'unlocked' : 'locked'">
          <div class="badge-ico" aria-hidden="true"><i class="bi" :class="a.unlocked ? a.icon : 'bi-lock'"></i></div>
          <div class="flex-grow-1" style="min-width:0">
            <div class="d-flex justify-content-between gap-2 flex-wrap"><h3>{{ a.title }}</h3>
              <span v-if="a.unlocked" class="chip tone-success"><i class="bi bi-check2" aria-hidden="true"></i> Unlocked</span>
              <span v-else class="chip neutral">Locked</span></div>
            <div class="small text-2 mb-2">{{ a.description }}</div>
            <div v-if="a.unlocked" class="small muted">Unlocked {{ LU.fmtDate(a.unlocked_at) }}</div>
            <template v-else>
              <div class="bar" role="progressbar" :aria-valuenow="a.progress" aria-valuemin="0" :aria-valuemax="a.target" :aria-label="a.title + ' progress'">
                <div :style="{width: (a.progress / a.target * 100) + '%'}"></div></div>
              <div class="small muted mt-1">{{ a.progress }} / {{ a.target }}</div>
            </template>
          </div>
        </article>
      </div>
    </section>`,
  };
})();
