(function () {
  const { ref, reactive, computed, onMounted, watch } = Vue;
  const C = window.LC;

  const EMPTY = { english: '', chinese: '', alternatives: '', definition: '', example_sentence: '', category: '', difficulty: 2, notes: '' };
  const EN_RE = /^[A-Za-z]+(?:[ '\-][A-Za-z]+)*$/;

  C.WordForm = {
    components: { Modal: C.Modal },
    props: { word: Object, categories: Array },
    emits: ['close', 'saved'],
    setup(props, { emit }) {
      const f = reactive(props.word
        ? { ...EMPTY, ...props.word, alternatives: (props.word.alternatives || []).join(', ') }
        : { ...EMPTY });
      const errors = reactive({});
      const saving = ref(false), serverError = ref('');
      function validate() {
        Object.keys(errors).forEach(k => delete errors[k]);
        const en = f.english.trim().replace(/\s+/g, ' ');
        if (!en) errors.english = 'English word is required.';
        else if (en.length > 64) errors.english = 'At most 64 characters.';
        else if (!EN_RE.test(en)) errors.english = 'Only letters, spaces, hyphens and apostrophes.';
        if (!f.chinese.trim()) errors.chinese = 'Chinese meaning is required.';
        else if (f.chinese.trim().length > 50) errors.chinese = 'At most 50 characters.';
        if (!f.definition.trim()) errors.definition = 'Definition is required.';
        else if (f.definition.trim().length > 300) errors.definition = 'At most 300 characters.';
        if (f.example_sentence.length > 300) errors.example_sentence = 'At most 300 characters.';
        if (f.category.length > 40) errors.category = 'At most 40 characters.';
        if (f.notes.length > 1000) errors.notes = 'At most 1000 characters.';
        const alts = f.alternatives.split(/[,，;；、\/\n]+/).map(s => s.trim()).filter(Boolean);
        if (alts.some(a => a.length > 50)) errors.alternatives = 'Each alternative must be at most 50 characters.';
        if (alts.length > 20) errors.alternatives = 'At most 20 alternatives.';
        return Object.keys(errors).length === 0;
      }
      async function save() {
        serverError.value = '';
        if (!validate()) return;
        saving.value = true;
        const body = {
          english: f.english, chinese: f.chinese, definition: f.definition, example_sentence: f.example_sentence,
          category: f.category, difficulty: Number(f.difficulty), notes: f.notes,
          alternatives: f.alternatives.split(/[,，;；、\/\n]+/).map(s => s.trim()).filter(Boolean),
        };
        try {
          const saved = props.word ? await API.put('/api/words/' + props.word.id, body) : await API.post('/api/words', body);
          LU.toast(props.word ? 'Word updated' : 'Word added', { text: saved.english, type: 'success' });
          emit('saved', saved);
        } catch (e) {
          if (e.code === 'duplicate_word') errors.english = e.message;
          else serverError.value = e.message;
        }
        saving.value = false;
      }
      return { f, errors, saving, serverError, save };
    },
    template: `<Modal :title="word ? 'Edit “' + word.english + '”' : 'Add a word'" wide @close="$emit('close')">
      <form @submit.prevent="save" novalidate id="word-form">
        <div class="grid grid-2">
          <div class="field"><label for="f-en">English word *</label>
            <input id="f-en" class="input-x" :class="{invalid: errors.english}" v-model="f.english" maxlength="64" autofocus :aria-invalid="!!errors.english" aria-describedby="f-en-e">
            <div class="err" id="f-en-e" v-if="errors.english">{{ errors.english }}</div></div>
          <div class="field"><label for="f-zh">Chinese meaning *</label>
            <input id="f-zh" class="input-x zh" :class="{invalid: errors.chinese}" v-model="f.chinese" maxlength="50" :aria-invalid="!!errors.chinese" aria-describedby="f-zh-e">
            <div class="err" id="f-zh-e" v-if="errors.chinese">{{ errors.chinese }}</div></div>
        </div>
        <div class="field mt-3"><label for="f-alt">Alternative translations</label>
          <input id="f-alt" class="input-x zh" :class="{invalid: errors.alternatives}" v-model="f.alternatives" placeholder="e.g. 抛弃, 舍弃">
          <div class="help" v-if="!errors.alternatives">Separate with commas. Any of these is accepted as correct.</div>
          <div class="err" v-else>{{ errors.alternatives }}</div></div>
        <div class="field mt-3"><label for="f-def">Definition *</label>
          <textarea id="f-def" class="textarea-x" :class="{invalid: errors.definition}" v-model="f.definition" maxlength="300" rows="2" :aria-invalid="!!errors.definition"></textarea>
          <div class="err" v-if="errors.definition">{{ errors.definition }}</div></div>
        <div class="field mt-3"><label for="f-ex">Example sentence</label>
          <textarea id="f-ex" class="textarea-x" v-model="f.example_sentence" maxlength="300" rows="2"></textarea>
          <div class="err" v-if="errors.example_sentence">{{ errors.example_sentence }}</div></div>
        <div class="grid grid-2 mt-3">
          <div class="field"><label for="f-cat">Category</label>
            <input id="f-cat" class="input-x" v-model="f.category" maxlength="40" list="cat-list" placeholder="e.g. verb">
            <datalist id="cat-list"><option v-for="c in categories" :key="c" :value="c"></option></datalist></div>
          <div class="field"><label for="f-diff">Difficulty</label>
            <select id="f-diff" class="select-x" v-model.number="f.difficulty"><option :value="1">1 · Easy</option><option :value="2">2 · Medium</option><option :value="3">3 · Hard</option></select></div>
        </div>
        <div class="field mt-3"><label for="f-notes">Notes</label>
          <textarea id="f-notes" class="textarea-x" v-model="f.notes" maxlength="1000" rows="2"></textarea></div>
        <div class="mt-3 small" style="color:var(--danger)" v-if="serverError" role="alert">{{ serverError }}</div>
      </form>
      <template #footer>
        <button class="btn-x btn-secondary-x" type="button" @click="$emit('close')" :disabled="saving">Cancel</button>
        <button class="btn-x btn-primary-x" type="submit" form="word-form" :disabled="saving">
          <span v-if="saving" class="spinner-border spinner-border-sm" aria-hidden="true"></span>{{ word ? 'Save changes' : 'Add word' }}</button>
      </template>
    </Modal>`,
  };

  C.WordDetail = {
    components: { Modal: C.Modal, MasteryPips: C.MasteryPips, ResultChip: C.ResultChip, LoadingState: C.LoadingState, ErrorState: C.ErrorState, EmptyState: C.EmptyState },
    props: { wordId: Number },
    emits: ['close', 'edit', 'delete', 'practise'],
    setup(props) {
      const w = ref(null), error = ref('');
      async function load() {
        error.value = '';
        try { w.value = await API.get('/api/words/' + props.wordId); } catch (e) { error.value = e.message; }
      }
      onMounted(load);
      return { w, error, load, LU, speak: LU.speak, speechSupported: LU.speechSupported };
    },
    template: `<Modal :title="w ? w.english : 'Word details'" wide @close="$emit('close')">
      <ErrorState v-if="error" :message="error" @retry="load"/>
      <LoadingState v-else-if="!w" :lines="5"/>
      <div v-else>
        <div class="d-flex align-items-center gap-2 flex-wrap mb-2">
          <span style="font-size:28px;font-weight:700">{{ w.english }}</span>
          <button v-if="speechSupported" class="icon-btn sm" @click="speak(w.english)" aria-label="Pronounce"><i class="bi bi-volume-up"></i></button>
          <span class="zh" style="font-size:20px">{{ w.chinese }}</span>
          <i v-if="w.is_starred" class="bi bi-star-fill star-on" aria-label="Starred"></i>
        </div>
        <div class="text-2">{{ w.definition }}</div>
        <div class="muted fst-italic mt-1" v-if="w.example_sentence">{{ w.example_sentence }}</div>
        <div class="row-x mt-2">
          <span class="chip neutral" v-if="w.category">{{ w.category }}</span>
          <span class="chip neutral">Difficulty {{ w.difficulty }}</span>
          <span class="chip neutral zh" v-for="a in w.alternatives" :key="a">{{ a }}</span>
        </div>
        <div class="small text-2 mt-2" v-if="w.notes" style="white-space:pre-wrap">{{ w.notes }}</div>
        <div class="divider"></div>
        <div class="grid grid-3" style="gap:12px">
          <div class="stat"><div class="label">Mastery</div><div class="value" style="font-size:22px">{{ w.mastery_level }}/10</div><MasteryPips :level="w.mastery_level"/></div>
          <div class="stat"><div class="label">Next review</div><div class="value" style="font-size:18px">{{ w.status === 'new' ? 'Not started' : LU.relTime(w.next_review) }}</div>
            <div class="hint" v-if="w.status !== 'new'">{{ LU.fmtDateTime(w.next_review) }}</div></div>
          <div class="stat"><div class="label">Answers</div><div class="value" style="font-size:22px">{{ w.attempt_stats.total }}</div>
            <div class="hint">{{ w.attempt_stats.correct }} correct · {{ w.attempt_stats.incorrect }} incorrect · reviewed {{ w.review_count }}×</div></div>
        </div>
        <div class="divider"></div>
        <h3 class="card-title">Attempt history</h3>
        <EmptyState v-if="!w.history.length" compact icon="bi-clock-history" text="No logged answers for this word yet."/>
        <div v-else class="table-scroll" style="max-height:260px;overflow-y:auto"><table class="table-x">
          <thead><tr><th scope="col">When</th><th scope="col">Direction</th><th scope="col">Answer</th><th scope="col">Result</th><th scope="col">Mastery</th></tr></thead>
          <tbody><tr v-for="a in w.history" :key="a.id">
            <td class="small">{{ LU.fmtDateTime(a.created_at_iso) }}</td><td class="small">{{ LU.modeLabel(a.mode) }}</td>
            <td>{{ a.user_input }}</td><td><ResultChip :result="a.result"/></td>
            <td class="small">{{ a.mastery_before === null ? '—' : a.mastery_before + ' → ' + a.mastery_after }}</td></tr></tbody>
        </table></div>
      </div>
      <template #footer v-if="w">
        <button class="btn-x btn-danger-x me-auto" @click="$emit('delete', w)"><i class="bi bi-trash"></i> Delete</button>
        <button class="btn-x btn-secondary-x" @click="$emit('practise', w)"><i class="bi bi-lightning"></i> Practise</button>
        <button class="btn-x btn-primary-x" @click="$emit('edit', w)"><i class="bi bi-pencil"></i> Edit</button>
      </template>
    </Modal>`,
  };

  C.LibraryPage = {
    components: { WordForm: C.WordForm, WordDetail: C.WordDetail, ConfirmDialog: C.ConfirmDialog, MasteryPips: C.MasteryPips,
                  LoadingState: C.LoadingState, ErrorState: C.ErrorState, EmptyState: C.EmptyState },
    props: { settings: Object, route: Object },
    emits: ['navigate', 'refresh-badges'],
    setup(props, { emit }) {
      const q = reactive({ search: '', category: '', difficulty: '', status: '', starred: false, sort: 'english', order: 'asc', page: 1 });
      const data = ref(null), error = ref(''), loading = ref(false);
      const editing = ref(null), adding = ref(false), detailId = ref(null), deleting = ref(null), deleteBusy = ref(false);
      let timer = null, seq = 0;
      async function load() {
        loading.value = true; error.value = '';
        const my = ++seq;
        try {
          const r = await API.get('/api/words', { ...q, page_size: 20 });
          if (my === seq) data.value = r;
        } catch (e) { if (my === seq) error.value = e.message; }
        if (my === seq) loading.value = false;
      }
      watch(() => q.search, () => { clearTimeout(timer); timer = setTimeout(() => { q.page = 1; load(); }, 250); });
      watch(() => [q.category, q.difficulty, q.status, q.starred, q.sort, q.order], () => { q.page = 1; load(); });
      watch(() => q.page, load);
      onMounted(load);

      function sortBy(col) {
        if (q.sort === col) q.order = q.order === 'asc' ? 'desc' : 'asc';
        else { q.sort = col; q.order = col === 'mastery' || col === 'reviews' ? 'desc' : 'asc'; }
      }
      function sortIcon(col) { return q.sort !== col ? 'bi-arrow-down-up muted' : q.order === 'asc' ? 'bi-sort-up' : 'bi-sort-down'; }
      async function toggleStar(w) {
        try {
          const r = await API.post('/api/words/' + w.id + '/star', { starred: !w.is_starred });
          w.is_starred = r.is_starred;
        } catch (e) { LU.toast('Could not update star', { text: e.message, type: 'error' }); }
      }
      async function confirmDelete() {
        deleteBusy.value = true;
        try {
          const r = await API.del('/api/words/' + deleting.value.id);
          LU.toast('Deleted “' + r.english + '”', { type: 'success', text: r.removed_attempts + ' answers and ' + r.removed_mistakes + ' mistakes removed.' });
          deleting.value = null; detailId.value = null;
          emit('refresh-badges');
          if (data.value && data.value.items.length === 1 && q.page > 1) q.page--; else load();
        } catch (e) { LU.toast('Delete failed', { text: e.message, type: 'error' }); }
        deleteBusy.value = false;
      }
      function onSaved() { editing.value = null; adding.value = false; load(); }
      async function practiseStarred() {
        try {
          const r = await API.get('/api/words', { starred: 1, page_size: 100 });
          if (!r.items.length) return LU.toast('No starred words', { text: 'Star words with the ☆ button first.', type: 'warning' });
          emit('navigate', 'learn', { ids: r.items.map(w => w.id).join(','), source: 'starred' });
        } catch (e) { LU.toast('Could not load starred words', { text: e.message, type: 'error' }); }
      }
      function statusChip(w) {
        if (w.status === 'new') return ['New', 'neutral'];
        if (w.mastered) return ['Mastered', 'tone-success'];
        if (w.status === 'due') return ['Due', 'tone-warning'];
        return ['Learning', 'tone-primary'];
      }
      const filtersActive = computed(() => q.search || q.category || q.difficulty || q.status || q.starred);
      function clearFilters() { Object.assign(q, { search: '', category: '', difficulty: '', status: '', starred: false }); }
      return { q, data, error, loading, load, editing, adding, detailId, deleting, deleteBusy, sortBy, sortIcon, toggleStar,
               confirmDelete, onSaved, practiseStarred, statusChip, filtersActive, clearFilters, LU };
    },
    template: `<section aria-labelledby="lib-h">
      <div class="page-head"><div><h1 id="lib-h">Vocabulary Library</h1>
        <p v-if="data">{{ LU.plural(data.total, 'word') }}{{ filtersActive ? ' match your filters' : ' in your library' }}</p><p v-else>Manage your words.</p></div>
        <div class="row-x">
          <button class="btn-x btn-secondary-x" @click="practiseStarred"><i class="bi bi-star"></i> Practise starred</button>
          <button class="btn-x btn-primary-x" @click="adding = true"><i class="bi bi-plus-lg"></i> Add word</button>
        </div>
      </div>

      <div class="card-x">
        <div class="filters" role="search">
          <div class="search"><i class="bi bi-search" aria-hidden="true"></i>
            <label for="lib-search" class="sr-only">Search words</label>
            <input id="lib-search" class="input-x" type="search" v-model="q.search" placeholder="Search English, Chinese or definition"></div>
          <label class="sr-only" for="lib-status">Status</label>
          <select id="lib-status" class="select-x" v-model="q.status"><option value="">All statuses</option><option value="new">New</option><option value="learning">Learning</option><option value="due">Due now</option><option value="mastered">Mastered</option></select>
          <label class="sr-only" for="lib-cat">Category</label>
          <select id="lib-cat" class="select-x" v-model="q.category"><option value="">All categories</option><option v-for="c in (data ? data.categories : [])" :key="c" :value="c">{{ c }}</option></select>
          <label class="sr-only" for="lib-diff">Difficulty</label>
          <select id="lib-diff" class="select-x" v-model="q.difficulty"><option value="">Any difficulty</option><option value="1">Easy</option><option value="2">Medium</option><option value="3">Hard</option></select>
          <button class="btn-x btn-secondary-x" :aria-pressed="q.starred" @click="q.starred = !q.starred" :style="q.starred ? 'border-color:var(--primary);color:var(--primary)' : ''">
            <i class="bi" :class="q.starred ? 'bi-star-fill' : 'bi-star'"></i> Starred</button>
          <button v-if="filtersActive" class="btn-ghost" @click="clearFilters">Clear</button>
        </div>

        <ErrorState v-if="error" :message="error" @retry="load"/>
        <LoadingState v-else-if="!data" :lines="6"/>
        <EmptyState v-else-if="!data.items.length" icon="bi-search" :title="filtersActive ? 'No matching words' : 'Your library is empty'"
          :text="filtersActive ? 'Try a different search or clear the filters.' : 'Add your first word to start learning.'">
          <button v-if="filtersActive" class="btn-x btn-secondary-x mt-2" @click="clearFilters">Clear filters</button>
          <button v-else class="btn-x btn-primary-x mt-2" @click="adding = true">Add word</button>
        </EmptyState>
        <template v-else>
          <div class="table-scroll word-table" :style="{opacity: loading ? .6 : 1}">
            <table class="table-x">
              <thead><tr>
                <th scope="col" style="width:40px"><span class="sr-only">Star</span></th>
                <th scope="col" :aria-sort="q.sort === 'english' ? (q.order === 'asc' ? 'ascending' : 'descending') : 'none'"><button class="sort" @click="sortBy('english')">Word <i class="bi" :class="sortIcon('english')"></i></button></th>
                <th scope="col">Meaning</th>
                <th scope="col" :aria-sort="q.sort === 'mastery' ? (q.order === 'asc' ? 'ascending' : 'descending') : 'none'"><button class="sort" @click="sortBy('mastery')">Mastery <i class="bi" :class="sortIcon('mastery')"></i></button></th>
                <th scope="col">Status</th>
                <th scope="col" :aria-sort="q.sort === 'next_review' ? (q.order === 'asc' ? 'ascending' : 'descending') : 'none'"><button class="sort" @click="sortBy('next_review')">Next review <i class="bi" :class="sortIcon('next_review')"></i></button></th>
                <th scope="col"><span class="sr-only">Actions</span></th>
              </tr></thead>
              <tbody>
                <tr v-for="w in data.items" :key="w.id" class="clickable" @click="detailId = w.id">
                  <td @click.stop><button class="icon-btn sm" @click="toggleStar(w)" :aria-pressed="w.is_starred" :aria-label="(w.is_starred ? 'Unstar ' : 'Star ') + w.english">
                    <i class="bi" :class="w.is_starred ? 'bi-star-fill star-on' : 'bi-star'"></i></button></td>
                  <td><b>{{ w.english }}</b><div class="small muted truncate" style="max-width:260px">{{ w.definition }}</div></td>
                  <td class="zh">{{ w.chinese }}</td>
                  <td><MasteryPips :level="w.mastery_level"/></td>
                  <td><span class="chip" :class="statusChip(w)[1]">{{ statusChip(w)[0] }}</span></td>
                  <td class="small text-2">{{ w.status === 'new' ? '—' : (w.status === 'due' ? 'due ' : '') + LU.relTime(w.next_review) }}</td>
                  <td @click.stop class="text-end text-nowrap">
                    <button class="icon-btn sm" @click="editing = w" :aria-label="'Edit ' + w.english"><i class="bi bi-pencil"></i></button>
                    <button class="icon-btn sm" @click="deleting = w" :aria-label="'Delete ' + w.english"><i class="bi bi-trash"></i></button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="word-cards">
            <div class="row-x mb-1">
              <label class="small muted" for="lib-sort-m">Sort</label>
              <select id="lib-sort-m" class="select-x" style="width:auto;min-height:36px;padding:4px 8px" v-model="q.sort"><option value="english">Word</option><option value="mastery">Mastery</option><option value="next_review">Next review</option></select>
              <button class="icon-btn sm" @click="q.order = q.order === 'asc' ? 'desc' : 'asc'" :aria-label="'Order: ' + q.order"><i class="bi" :class="q.order === 'asc' ? 'bi-sort-up' : 'bi-sort-down'"></i></button>
            </div>
            <div v-for="w in data.items" :key="w.id" class="d-flex gap-1 align-items-start">
              <button class="word-card" @click="detailId = w.id">
                <div class="flex-grow-1" style="min-width:0">
                  <div class="d-flex justify-content-between gap-2"><b>{{ w.english }}</b><span class="chip" :class="statusChip(w)[1]">{{ statusChip(w)[0] }}</span></div>
                  <div class="zh text-2">{{ w.chinese }}</div>
                  <div class="d-flex justify-content-between align-items-center mt-1"><MasteryPips :level="w.mastery_level"/><span class="small muted">{{ w.status === 'new' ? 'new' : (w.status === 'due' ? 'due ' : '') + LU.relTime(w.next_review) }}</span></div>
                </div>
              </button>
              <button class="icon-btn sm" @click="toggleStar(w)" :aria-pressed="w.is_starred" :aria-label="(w.is_starred ? 'Unstar ' : 'Star ') + w.english">
                <i class="bi" :class="w.is_starred ? 'bi-star-fill star-on' : 'bi-star'"></i></button>
            </div>
          </div>
          <nav class="pager" aria-label="Pagination">
            <span class="small muted">Page {{ data.page }} of {{ data.pages }} · {{ data.total }} words</span>
            <div class="row-x">
              <button class="btn-x btn-secondary-x btn-sm-x" :disabled="q.page <= 1" @click="q.page--"><i class="bi bi-chevron-left"></i> Prev</button>
              <button class="btn-x btn-secondary-x btn-sm-x" :disabled="q.page >= data.pages" @click="q.page++">Next <i class="bi bi-chevron-right"></i></button>
            </div>
          </nav>
        </template>
      </div>

      <WordForm v-if="adding || editing" :word="editing" :categories="data ? data.categories : []" @close="adding = false; editing = null" @saved="onSaved"/>
      <WordDetail v-if="detailId && !editing && !deleting" :word-id="detailId" @close="detailId = null"
        @edit="w => { editing = w; detailId = null }" @delete="w => deleting = w"
        @practise="w => $emit('navigate', 'learn', { ids: String(w.id), source: 'starred' })"/>
      <ConfirmDialog v-if="deleting" :title="'Delete “' + deleting.english + '”?'" danger confirm-label="Delete word" :busy="deleteBusy"
        message="This permanently removes the word together with its answer history and logged mistakes. This cannot be undone."
        @cancel="deleting = null" @confirm="confirmDelete"/>
    </section>`,
  };
})();
