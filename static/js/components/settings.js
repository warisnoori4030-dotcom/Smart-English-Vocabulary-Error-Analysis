(function () {
  const { ref, reactive, onMounted } = Vue;
  const C = window.LC;

  C.SettingsPage = {
    components: { Modal: C.Modal, LoadingState: C.LoadingState },
    props: { settings: Object, route: Object },
    emits: ['settings-changed', 'refresh-badges'],
    setup(props, { emit }) {
      const name = ref(props.settings.user_name || '');
      const savingName = ref(false);
      const resetOpen = ref(false), resetText = ref(''), resetBusy = ref(false), resetError = ref('');
      const notifSupported = 'Notification' in window;
      const notifPermission = ref(notifSupported ? Notification.permission : 'unsupported');

      async function save(changes, silent) {
        try {
          const s = await API.put('/api/settings', changes);
          emit('settings-changed', s);
          if (!silent) LU.toast('Settings saved', { type: 'success' });
          return true;
        } catch (e) { LU.toast('Could not save settings', { text: e.message, type: 'error' }); return false; }
      }
      async function saveName() {
        savingName.value = true;
        await save({ user_name: name.value });
        savingName.value = false;
      }
      async function toggleBrowserNotifications(on) {
        if (on && notifSupported && Notification.permission !== 'granted') {
          const p = await Notification.requestPermission();
          notifPermission.value = p;
          if (p !== 'granted') { LU.toast('Permission not granted', { text: 'Browser notifications stay off. In-app reminders still work.', type: 'warning' }); return; }
        }
        save({ browser_notifications: on }, true);
      }
      function exportData(fmt, table) {
        const url = '/api/export?format=' + fmt + (table ? '&table=' + table : '');
        const a = document.createElement('a');
        a.href = url; a.download = ''; document.body.appendChild(a); a.click(); a.remove();
      }
      async function doReset() {
        resetError.value = '';
        resetBusy.value = true;
        try {
          const r = await API.post('/api/reset', { confirm: resetText.value });
          LU.toast('Progress reset', { text: 'Backup saved as ' + r.backup + '. ' + r.words_kept + ' words kept.', type: 'success', timeout: 8000 });
          resetOpen.value = false; resetText.value = '';
          emit('refresh-badges');
        } catch (e) { resetError.value = e.message; }
        resetBusy.value = false;
      }
      return { speechSupported: LU.speechSupported, name, savingName, saveName, save, notifSupported, notifPermission, toggleBrowserNotifications, exportData,
               resetOpen, resetText, resetBusy, resetError, doReset, goals: [10, 20, 30, 50] };
    },
    template: `<section aria-labelledby="set-h">
      <div class="page-head"><div><h1 id="set-h">Settings</h1><p>Preferences are saved to your local database.</p></div></div>
      <div class="grid grid-2">
        <div class="stack">
          <div class="card-x">
            <h2 class="card-title">Profile</h2>
            <form class="field" @submit.prevent="saveName">
              <label for="s-name">Your name</label>
              <div class="d-flex gap-2"><input id="s-name" class="input-x" v-model="name" maxlength="40" placeholder="Shown on the dashboard">
                <button class="btn-x btn-primary-x" type="submit" :disabled="savingName || name === settings.user_name">Save</button></div>
            </form>
          </div>
          <div class="card-x">
            <h2 class="card-title">Learning</h2>
            <div class="field mb-3"><label id="s-goal-l">Daily goal (answers per day)</label>
              <div class="seg" role="group" aria-labelledby="s-goal-l">
                <button v-for="g in goals" :key="g" :aria-pressed="settings.daily_goal === g" @click="save({daily_goal: g}, true)">{{ g }}</button></div></div>
            <div class="field mb-2"><label id="s-mode-l">Default direction</label>
              <div class="seg" role="group" aria-labelledby="s-mode-l">
                <button :aria-pressed="settings.default_mode === 'en_to_zh'" @click="save({default_mode: 'en_to_zh'}, true)">EN → 中文</button>
                <button :aria-pressed="settings.default_mode === 'zh_to_en'" @click="save({default_mode: 'zh_to_en'}, true)">中文 → EN</button></div></div>
            <div class="switch"><div><div class="t" id="s-sim">Show similarity score</div><div class="d">Display how close a wrong answer was.</div></div>
              <label class="toggle"><input type="checkbox" aria-labelledby="s-sim" :checked="settings.show_similarity" @change="save({show_similarity: $event.target.checked}, true)"><span></span></label></div>
            <div class="switch"><div><div class="t" id="s-pro">Auto-pronounce</div><div class="d">Speak the English word automatically{{ speechSupported ? '' : ' (not supported in this browser)' }}.</div></div>
              <label class="toggle"><input type="checkbox" aria-labelledby="s-pro" :checked="settings.auto_pronounce" @change="save({auto_pronounce: $event.target.checked}, true)"><span></span></label></div>
          </div>
          <div class="card-x">
            <h2 class="card-title">Appearance</h2>
            <div class="seg" role="group" aria-label="Theme">
              <button :aria-pressed="settings.theme === 'light'" @click="save({theme: 'light'}, true)"><i class="bi bi-sun"></i> Light</button>
              <button :aria-pressed="settings.theme === 'dark'" @click="save({theme: 'dark'}, true)"><i class="bi bi-moon-stars"></i> Dark</button>
              <button :aria-pressed="settings.theme === 'system'" @click="save({theme: 'system'}, true)"><i class="bi bi-circle-half"></i> System</button>
            </div>
          </div>
        </div>
        <div class="stack">
          <div class="card-x">
            <h2 class="card-title">Notifications</h2>
            <div class="switch"><div><div class="t" id="s-n1">In-app reminders</div><div class="d">A toast when words are due for review.</div></div>
              <label class="toggle"><input type="checkbox" aria-labelledby="s-n1" :checked="settings.notifications" @change="save({notifications: $event.target.checked}, true)"><span></span></label></div>
            <div class="switch"><div><div class="t" id="s-n2">Browser notifications</div>
              <div class="d" v-if="!notifSupported">Not supported in this browser.</div>
              <div class="d" v-else-if="notifPermission === 'denied'">Blocked in your browser settings.</div>
              <div class="d" v-else>Also show a system notification while the app is open (asks for permission).</div></div>
              <label class="toggle"><input type="checkbox" aria-labelledby="s-n2" :disabled="!notifSupported || notifPermission === 'denied'"
                :checked="settings.browser_notifications && notifPermission === 'granted'" @change="toggleBrowserNotifications($event.target.checked)"><span></span></label></div>
          </div>
          <div class="card-x">
            <h2 class="card-title">Export data</h2>
            <p class="small text-2">Download everything (words, answers, mistakes, sessions, settings) or a single table as CSV.</p>
            <div class="row-x">
              <button class="btn-x btn-secondary-x" @click="exportData('json')"><i class="bi bi-filetype-json"></i> Full JSON</button>
              <button class="btn-x btn-secondary-x" @click="exportData('csv', 'words')"><i class="bi bi-filetype-csv"></i> Words CSV</button>
              <button class="btn-x btn-secondary-x" @click="exportData('csv', 'attempts')"><i class="bi bi-filetype-csv"></i> Answers CSV</button>
              <button class="btn-x btn-secondary-x" @click="exportData('csv', 'mistakes')"><i class="bi bi-filetype-csv"></i> Mistakes CSV</button>
            </div>
          </div>
          <div class="card-x" style="border-color:color-mix(in srgb, var(--danger) 35%, var(--border))">
            <h2 class="card-title" style="color:var(--danger)">Reset progress</h2>
            <p class="small text-2">Clears mastery, review schedule, answers, mistakes, sessions and achievements. Your words and settings are kept, and a database backup is saved first.</p>
            <button class="btn-x btn-danger-x" @click="resetOpen = true"><i class="bi bi-arrow-counterclockwise"></i> Reset progress…</button>
          </div>
        </div>
      </div>

      <Modal v-if="resetOpen" title="Reset all progress?" @close="resetOpen = false; resetText = ''; resetError = ''">
        <p class="text-2">This clears all learning progress. A backup of the database is created first. Type <b class="mono">RESET</b> to confirm.</p>
        <label for="reset-confirm" class="sr-only">Type RESET to confirm</label>
        <input id="reset-confirm" class="input-x mono" v-model="resetText" autocomplete="off" placeholder="RESET" autofocus @keyup.enter="resetText === 'RESET' && doReset()">
        <div class="small mt-2" style="color:var(--danger)" v-if="resetError" role="alert">{{ resetError }}</div>
        <template #footer>
          <button class="btn-x btn-secondary-x" @click="resetOpen = false; resetText = ''">Cancel</button>
          <button class="btn-x btn-danger-x" :disabled="resetText !== 'RESET' || resetBusy" @click="doReset">
            <span v-if="resetBusy" class="spinner-border spinner-border-sm" aria-hidden="true"></span> Reset progress</button>
        </template>
      </Modal>
    </section>`,
  };
})();
