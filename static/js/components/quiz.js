/* QuizRunner: one learning session (learn / review / practice / mistakes).
   Input is locked after submitting; the backend also rejects a second answer to the same question token. */
(function () {
  const { ref, reactive, computed, onMounted, onBeforeUnmount, nextTick } = Vue;
  const C = window.LC;

  C.QuizRunner = {
    components: { ResultChip: C.ResultChip, MasteryPips: C.MasteryPips, LoadingState: C.LoadingState, ErrorState: C.ErrorState, EmptyState: C.EmptyState },
    props: {
      kind: { type: String, default: 'learn' },      // learn | review | practice | mistakes
      wordIds: { type: Array, default: null },        // restrict to these words (mistakes / starred)
      settings: Object,
      title: String,
    },
    emits: ['navigate', 'refresh-badges', 'finished'],
    setup(props, { emit }) {
      const mode = ref(props.settings.default_mode || 'en_to_zh');
      const phase = ref('loading');   // loading | question | answered | nothing_due | summary | error
      const q = ref(null);
      const nothing = ref(null);
      const feedback = ref(null);
      const input = ref('');
      const busy = ref(false);
      const error = ref('');
      const inlineError = ref('');
      const session = ref(null);
      const summary = ref(null);
      const answered = ref(0);
      const remaining = ref(props.wordIds ? [...props.wordIds] : null);
      const totalPlanned = props.wordIds ? props.wordIds.length : null;
      const inputEl = ref(null);
      const nextBtn = ref(null);
      let lastWordId = null;

      const apiKind = computed(() => (props.kind === 'learn' || props.kind === 'review') ? props.kind : 'practice');

      async function start() {
        phase.value = 'loading';
        error.value = '';
        try {
          session.value = await API.post('/api/sessions', { kind: props.kind, mode: mode.value });
          await loadNext();
        } catch (e) { error.value = e.message; phase.value = 'error'; }
      }

      async function loadNext() {
        inlineError.value = '';
        if (remaining.value && remaining.value.length === 0) return finish();
        phase.value = 'loading';
        try {
          const res = await API.getRaw('/api/words/next', {
            mode: mode.value, kind: apiKind.value, exclude: lastWordId,
            session_id: session.value ? session.value.id : null,
            word_ids: remaining.value ? remaining.value.join(',') : null,
          });
          if (res.nothing_due) { nothing.value = res; phase.value = 'nothing_due'; return; }
          q.value = res;
          input.value = '';
          feedback.value = null;
          phase.value = 'question';
          if (props.settings.auto_pronounce && mode.value === 'en_to_zh') LU.speak(res.english);
          nextTick(() => inputEl.value && inputEl.value.focus());
        } catch (e) {
          if (e.code === 'session_finished') return finish();
          error.value = e.message; phase.value = 'error';
        }
      }

      async function submit() {
        if (phase.value === 'answered') return loadNext();
        if (phase.value !== 'question' || busy.value) return;
        if (!input.value.trim()) { inlineError.value = 'Type an answer first.'; return; }
        busy.value = true;
        inlineError.value = '';
        try {
          const res = await API.postRaw('/api/check', {
            word_id: q.value.id, user_input: input.value, mode: q.value.mode, question_token: q.value.question_token,
          });
          feedback.value = res;
          phase.value = 'answered';
          answered.value++;
          lastWordId = q.value.id;
          if (remaining.value) remaining.value = remaining.value.filter(id => id !== q.value.id);
          LU.announceAchievements(res.achievements_unlocked);
          if (res.newly_mastered) LU.toast('Word mastered!', { text: '“' + q.value.english + '” reached mastery level 5.', type: 'success', icon: 'bi-patch-check' });
          if (props.settings.auto_pronounce && mode.value === 'zh_to_en') LU.speak(q.value.english);
          emit('refresh-badges');
          nextTick(() => nextBtn.value && nextBtn.value.focus());
        } catch (e) {
          if (e.code === 'already_answered') { phase.value = 'answered'; inlineError.value = e.message; }
          else inlineError.value = e.message;
        } finally { busy.value = false; }
      }

      async function finish() {
        if (!session.value) return;
        phase.value = 'loading';
        try {
          summary.value = await API.post('/api/sessions/' + session.value.id + '/finish');
          LU.announceAchievements(summary.value.achievements_unlocked);
          phase.value = 'summary';
          emit('refresh-badges');
          emit('finished', summary.value);
        } catch (e) { error.value = e.message; phase.value = 'error'; }
      }

      function setMode(m) {
        if (m === mode.value || busy.value) return;
        mode.value = m;
        lastWordId = null;
        if (phase.value !== 'summary') loadNext();
      }

      function restart() {
        session.value = null; summary.value = null; answered.value = 0; lastWordId = null;
        remaining.value = props.wordIds ? [...props.wordIds] : null;
        start();
      }

      // Accepted Chinese forms, used to decide whether the example reveals the answer.
      const exampleHtml = computed(() => {
        const w = q.value;
        if (!w || !w.example_sentence) return null;
        if (mode.value === 'zh_to_en' && phase.value !== 'answered') return LU.blankWord(w.example_sentence, w.english);
        if (mode.value === 'en_to_zh' && phase.value !== 'answered') {
          const forms = [w.chinese, ...(w.alternatives || [])].flatMap(s => s.split(/[；;，,、/]/)).map(s => s.trim()).filter(Boolean);
          if (forms.some(f => w.example_sentence.includes(f))) return null;
        }
        return LU.escapeHtml(w.example_sentence);
      });

      const progress = computed(() => {
        if (totalPlanned) return { done: answered.value, total: totalPlanned };
        if (props.kind === 'review' && q.value && q.value.due) {
          const left = phase.value === 'answered' ? Math.max(0, q.value.due.due_now - 1) : q.value.due.due_now;
          return { done: answered.value, total: answered.value + left };
        }
        return null;
      });

      onMounted(start);
      onBeforeUnmount(() => { if (LU.speechSupported) window.speechSynthesis.cancel(); });

      return {
        mode, phase, q, nothing, feedback, input, busy, error, inlineError, session, summary, answered, progress,
        inputEl, nextBtn, exampleHtml, submit, loadNext, finish, setMode, restart, start,
        speak: LU.speak, speechSupported: LU.speechSupported, LU,
      };
    },
    template: `<div class="card-x quiz-card">
      <div class="d-flex justify-content-between align-items-center gap-2 flex-wrap mb-2">
        <div class="seg" role="group" aria-label="Question direction">
          <button :aria-pressed="mode === 'en_to_zh'" @click="setMode('en_to_zh')" :disabled="busy">EN → 中文</button>
          <button :aria-pressed="mode === 'zh_to_en'" @click="setMode('zh_to_en')" :disabled="busy">中文 → EN</button>
        </div>
        <div class="row-x">
          <span class="chip neutral" v-if="answered">{{ LU.plural(answered, 'answer') }} this session</span>
          <button v-if="session && answered && phase !== 'summary'" class="btn-x btn-secondary-x btn-sm-x" @click="finish"><i class="bi bi-flag"></i> End session</button>
        </div>
      </div>

      <div v-if="progress && phase !== 'summary'" class="mb-2" aria-label="Session progress">
        <div class="d-flex justify-content-between small muted mb-1"><span>Session progress</span><span>{{ progress.done }} / {{ progress.total }}</span></div>
        <div class="bar" role="progressbar" :aria-valuenow="progress.done" aria-valuemin="0" :aria-valuemax="progress.total">
          <div :style="{width: (progress.total ? progress.done / progress.total * 100 : 0) + '%'}"></div></div>
      </div>

      <div v-if="phase === 'loading'" class="py-4"><LoadingState :lines="3" label="Loading question"/></div>
      <ErrorState v-else-if="phase === 'error'" :message="error" @retry="session ? loadNext() : start()"/>

      <div v-else-if="phase === 'nothing_due'">
        <EmptyState icon="bi-calendar-check" title="Nothing due right now"
          :text="nothing.next_due_at ? 'Next review ' + LU.relTime(nothing.next_due_at) + ' (' + LU.fmtDateTime(nothing.next_due_at) + ').' : 'Every word is either new or scheduled for later.'">
          <div class="row-x justify-content-center mt-2">
            <button class="btn-x btn-primary-x" @click="$emit('navigate', 'learn', { practice: 1 })" v-if="kind !== 'practice'"><i class="bi bi-lightning"></i> Practice anyway</button>
            <button class="btn-x btn-secondary-x" @click="finish" v-if="answered"><i class="bi bi-flag"></i> See session summary</button>
          </div>
        </EmptyState>
      </div>

      <div v-else-if="phase === 'summary'" class="summary">
        <div class="summary-hero">
          <div class="small-caps">Session complete</div>
          <div class="big">{{ summary.accuracy === null ? '—' : LU.pct(summary.accuracy) }}</div>
          <div class="muted">accuracy</div>
        </div>
        <div class="grid grid-3 mb-3">
          <div class="card-x tight stat"><div class="label">Answered</div><div class="value">{{ summary.answered }}</div></div>
          <div class="card-x tight stat"><div class="label">Correct</div><div class="value" style="color:var(--success)">{{ summary.correct }}</div></div>
          <div class="card-x tight stat"><div class="label">Incorrect</div><div class="value" style="color:var(--danger)">{{ summary.incorrect }}</div></div>
          <div class="card-x tight stat"><div class="label">Words improved</div><div class="value">{{ summary.words_improved }}</div></div>
          <div class="card-x tight stat"><div class="label">Time spent</div><div class="value">{{ LU.fmtDuration(summary.time_spent_seconds) }}</div></div>
          <div class="card-x tight stat"><div class="label">Newly mastered</div><div class="value">{{ summary.newly_mastered.length }}</div>
            <div class="hint" v-if="summary.newly_mastered.length">{{ summary.newly_mastered.map(w => w.english).join(', ') }}</div></div>
        </div>
        <div class="row-x justify-content-center">
          <button class="btn-x btn-primary-x" @click="restart"><i class="bi bi-arrow-repeat"></i> Start another session</button>
          <button class="btn-x btn-secondary-x" @click="$emit('navigate', 'dashboard')">Back to dashboard</button>
        </div>
      </div>

      <div v-else-if="q">
        <div class="d-flex justify-content-between align-items-center flex-wrap gap-2">
          <div class="row-x">
            <span class="chip" :class="{ 'tone-warning': q.kind === 'review', 'tone-primary': q.kind === 'new', 'neutral': q.kind === 'practice' }">
              {{ q.kind === 'review' ? 'Review' : q.kind === 'new' ? 'New word' : 'Practice' }}</span>
            <span class="chip neutral" v-if="q.category">{{ q.category }}</span>
            <i v-if="q.is_starred" class="bi bi-star-fill star-on" aria-label="Starred"></i>
          </div>
          <div class="row-x small muted"><span>Mastery</span><MasteryPips :level="q.mastery_level"/></div>
        </div>

        <div class="flash">
          <div class="small-caps mb-2">{{ mode === 'en_to_zh' ? 'What does this word mean in Chinese?' : 'Which English word matches?' }}</div>
          <div class="d-flex justify-content-center align-items-center gap-2">
            <div class="prompt-word" :class="{zh: mode === 'zh_to_en'}" :lang="mode === 'zh_to_en' ? 'zh' : 'en'">{{ mode === 'en_to_zh' ? q.english : q.chinese }}</div>
            <button v-if="speechSupported && (mode === 'en_to_zh' || phase === 'answered')" class="icon-btn" @click="speak(q.english)" aria-label="Pronounce the English word">
              <i class="bi bi-volume-up"></i></button>
          </div>
          <div class="definition">“{{ q.definition }}”</div>
          <div class="example" v-if="exampleHtml" v-html="exampleHtml"></div>
        </div>

        <form @submit.prevent="submit" class="answer-row" autocomplete="off">
          <label for="answer" class="sr-only">Your answer</label>
          <input id="answer" ref="inputEl" v-model="input" class="input-x" :class="{zh: mode === 'en_to_zh'}" maxlength="100"
            :placeholder="mode === 'en_to_zh' ? 'Type the Chinese meaning…' : 'Type the English word…'"
            :disabled="phase === 'answered' || busy" :lang="mode === 'en_to_zh' ? 'zh' : 'en'" spellcheck="false" autocapitalize="off">
          <button v-if="phase === 'question'" type="submit" class="btn-x btn-primary-x" :disabled="busy">
            <span v-if="busy" class="spinner-border spinner-border-sm" aria-hidden="true"></span> Submit</button>
          <button v-else type="button" ref="nextBtn" class="btn-x btn-primary-x" @click="loadNext">Next <i class="bi bi-arrow-right"></i></button>
        </form>
        <div class="small mt-2" style="color:var(--danger)" v-if="inlineError" role="alert">{{ inlineError }}</div>
        <div class="small muted mt-2" v-if="phase === 'question' && !inlineError">Press <span class="kbd">Enter</span> to submit</div>

        <div v-if="feedback" class="feedback" :class="feedback.result" role="status" aria-live="polite">
          <div class="fb-title"><i class="bi" :class="LU.RESULT_META[feedback.result].icon" aria-hidden="true"></i>{{ LU.RESULT_META[feedback.result].label }}</div>
          <div class="mt-1">{{ feedback.explanation }}</div>
          <div class="fb-grid">
            <div><div class="k">Correct answer</div><div class="v" :class="{zh: mode === 'en_to_zh'}">{{ feedback.correct_word }}</div></div>
            <div v-if="feedback.accepted_answers.length > 1"><div class="k">Also accepted</div><div class="v zh">{{ feedback.accepted_answers.filter(a => a !== feedback.correct_word).join('、') }}</div></div>
            <div v-if="settings.show_similarity"><div class="k">Similarity</div><div class="v">{{ Math.round(feedback.similarity * 100) }}%</div></div>
            <div><div class="k">Mastery</div><div class="v">{{ feedback.mastery_before }} → {{ feedback.mastery_after }}</div></div>
            <div><div class="k">Next review</div><div class="v" :title="LU.fmtDateTime(feedback.next_review)">{{ LU.relTime(feedback.next_review) }}</div></div>
          </div>
          <div class="small muted mt-2" v-if="feedback.practice">Practice answer — logged, but your review schedule was not moved earlier.</div>
        </div>
      </div>
    </div>`,
  };
})();
