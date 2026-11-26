/* Root app: hash router (#/page?query), settings + theme, due badge, reminders. */
(function () {
  const { createApp, reactive, ref, computed, onMounted, watch } = Vue;
  const C = window.LC;

  const NAV = [
    { id: 'dashboard', label: 'Dashboard', icon: 'bi-grid-1x2', page: 'DashboardPage' },
    { id: 'learn', label: 'Learn', icon: 'bi-mortarboard', page: 'LearnPage' },
    { id: 'review', label: 'Smart Review', icon: 'bi-arrow-repeat', page: 'ReviewPage' },
    { id: 'mistakes', label: 'Error Analysis', icon: 'bi-journal-x', page: 'MistakesPage' },
    { id: 'library', label: 'Library', icon: 'bi-collection', page: 'LibraryPage' },
    { id: 'analytics', label: 'Analytics', icon: 'bi-graph-up', page: 'AnalyticsPage' },
    { id: 'achievements', label: 'Achievements', icon: 'bi-trophy', page: 'AchievementsPage' },
    { id: 'settings', label: 'Settings', icon: 'bi-gear', page: 'SettingsPage' },
  ];
  const DEFAULT_SETTINGS = { user_name: '', daily_goal: 20, default_mode: 'en_to_zh', theme: 'system', notifications: true,
                             browser_notifications: false, show_similarity: true, auto_pronounce: false };

  function parseHash() {
    const raw = location.hash.replace(/^#\/?/, '');
    const [path, qs] = raw.split('?');
    const page = NAV.some(n => n.id === path) ? path : 'dashboard';
    const query = Object.fromEntries(new URLSearchParams(qs || ''));
    return { page, query, key: qs || '' };
  }

  const darkMq = window.matchMedia('(prefers-color-scheme: dark)');
  function applyTheme(theme) {
    localStorage.setItem('lingua-theme', theme);
    const resolved = theme === 'system' ? (darkMq.matches ? 'dark' : 'light') : theme;
    if (document.documentElement.getAttribute('data-theme') !== resolved) {
      document.documentElement.setAttribute('data-theme', resolved);
      window.dispatchEvent(new Event('lingua-theme'));
    }
  }

  const app = createApp({
    setup() {
      const route = reactive(parseHash());
      const navOpen = ref(false);
      const settings = reactive({ ...DEFAULT_SETTINGS, theme: localStorage.getItem('lingua-theme') || 'system' });
      const badges = reactive({ due: 0 });
      let reminded = false;

      window.addEventListener('hashchange', () => {
        Object.assign(route, parseHash());
        navOpen.value = false;
        const main = document.getElementById('main');
        if (main) { main.focus({ preventScroll: true }); window.scrollTo(0, 0); }
      });
      darkMq.addEventListener('change', () => { if (settings.theme === 'system') applyTheme('system'); });

      const currentPage = computed(() => (NAV.find(n => n.id === route.page) || NAV[0]).page);
      watch(() => route.page, p => { document.title = (NAV.find(n => n.id === p) || NAV[0]).label + ' · Lingua Pro'; }, { immediate: true });

      function go(page, query) {
        const qs = query ? '?' + new URLSearchParams(query).toString() : '';
        const target = '#/' + page + qs;
        if (location.hash === target) Object.assign(route, parseHash(), { key: qs + Date.now() });
        else location.hash = target;
      }

      async function loadBadges() {
        try {
          const s = await API.getRaw('/api/stats');
          badges.due = s.due_now;
          if (!reminded) {
            reminded = true;
            if (s.due_now > 0 && settings.notifications) {
              LU.toast(LU.plural(s.due_now, 'word') + ' due for review', { text: 'Open Smart Review to keep your streak going.', type: 'warning', icon: 'bi-bell' });
            }
            if (s.due_now > 0 && settings.browser_notifications && 'Notification' in window && Notification.permission === 'granted') {
              try { new Notification('Lingua Pro', { body: LU.plural(s.due_now, 'word') + ' due for review.' }); } catch (e) { /* ignore */ }
            }
          }
        } catch (e) { /* badge is non-critical */ }
      }

      function onSettingsChanged(s) {
        Object.assign(settings, s);
        applyTheme(settings.theme);
      }
      async function cycleTheme() {
        const order = ['light', 'dark', 'system'];
        const next = order[(order.indexOf(settings.theme) + 1) % 3];
        settings.theme = next;
        applyTheme(next);
        try { await API.put('/api/settings', { theme: next }); }
        catch (e) { LU.toast('Could not save theme', { text: e.message, type: 'error' }); }
      }
      const themeIcon = computed(() => ({ light: 'bi-sun', dark: 'bi-moon-stars', system: 'bi-circle-half' }[settings.theme]));

      onMounted(async () => {
        try {
          const s = await API.get('/api/settings');
          Object.assign(settings, s);
          applyTheme(settings.theme);
        } catch (e) {
          LU.toast('Could not load settings', { text: e.message, type: 'error' });
        }
        loadBadges();
      });

      return { route, nav: NAV, navOpen, settings, badges, currentPage, go, loadBadges, onSettingsChanged, cycleTheme, themeIcon };
    },
  });

  Object.entries(C).forEach(([name, comp]) => app.component(name, comp));
  app.config.errorHandler = (err) => {
    console.error(err);
    LU.toast('Unexpected error', { text: String(err && err.message || err), type: 'error' });
  };
  app.mount('#app');
})();
