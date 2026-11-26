(function () {
  const { computed } = Vue;
  const C = window.LC;

  /* Learn page. Query params (from the hash): practice=1, ids=1,2,3 & source=mistakes|starred */
  C.LearnPage = {
    components: { QuizRunner: C.QuizRunner },
    props: { settings: Object, route: Object },
    emits: ['navigate', 'refresh-badges'],
    setup(props) {
      const query = props.route.query || {};
      const ids = query.ids ? query.ids.split(',').map(Number).filter(n => n > 0) : null;
      const kind = ids ? (query.source === 'mistakes' ? 'mistakes' : 'practice') : (query.practice ? 'practice' : 'learn');
      const heading = computed(() => ({
        learn: ['Learn', 'Due reviews first, then new words. Your answers update the review schedule.'],
        practice: ids ? ['Practise selected words', LU.plural(ids.length, 'word') + ' selected. Answers are logged; early practice never pulls reviews earlier.']
                      : ['Practice', 'Free practice with any word — lowest mastery and longest-unseen first.'],
        mistakes: ['Practise mistakes', LU.plural(ids ? ids.length : 0, 'word') + ' you have missed before.'],
      }[kind]));
      return { ids, kind, heading };
    },
    template: `<section aria-labelledby="learn-h">
      <div class="page-head"><div><h1 id="learn-h">{{ heading[0] }}</h1><p>{{ heading[1] }}</p></div>
        <button v-if="kind !== 'learn'" class="btn-x btn-secondary-x" @click="$emit('navigate', 'learn')"><i class="bi bi-arrow-left"></i> Regular learning</button>
      </div>
      <QuizRunner :kind="kind" :word-ids="ids" :settings="settings" @navigate="(p, q) => $emit('navigate', p, q)" @refresh-badges="$emit('refresh-badges')"/>
    </section>`,
  };
})();
