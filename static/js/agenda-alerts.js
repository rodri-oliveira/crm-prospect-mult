/* Shared across pages and HTMX navigation; never reload a form to show an alert. */
(function () {
    const version = '20261204-single-agenda-1';
    if (window.__crmAgendaAlerts?.version === version) {
        window.__crmAgendaAlerts.refresh();
        return;
    }
    window.__crmAgendaAlerts?.stop?.();
    let inFlight = false;
    const controller = new AbortController();
    function showUnavailable() {
        const warning = 'Atualização indisponível. Consulte a agenda.';
        for (const suffix of ['', '-mobile']) {
            const notice = document.getElementById('aviso-agendamentos' + suffix);
            const link = document.getElementById('nav-agendamentos' + suffix);
            if (notice && !notice.textContent.includes(warning)) {
                notice.textContent = [notice.textContent, warning].filter(Boolean).join(' · ');
            }
            if (link) {
                link.title = notice?.textContent || warning;
                link.setAttribute('aria-label', `Agendamentos: ${link.title}`);
            }
        }
    }
    function render(data) {
        const keys = ['total', 'hoje', 'atrasados', 'urgentes'];
        if (!data || !keys.every(key => Number.isInteger(data[key]) && data[key] >= 0)) { showUnavailable(); return; }
        const overdue = data.atrasados > 0;
        const urgent = data.urgentes > 0;
        const parts = [];
        if (overdue) parts.push(`Atrasados: ${data.atrasados}`);
        if (urgent) parts.push(`Em até 1h: ${data.urgentes}`);
        const summary = parts.join(' · ') || (data.total ? `Hoje: ${data.hoje}` : '');
        for (const suffix of ['', '-mobile']) {
            const link = document.getElementById('nav-agendamentos' + suffix);
            const badge = document.getElementById('badge-agendamentos' + suffix);
            const notice = document.getElementById('aviso-agendamentos' + suffix);
            if (link) {
                link.setAttribute('href', data.mostrar_futuros ? '/agendamentos?todos=1' : '/agendamentos');
                link.style.backgroundColor = overdue ? '#fef2f2' : urgent ? '#fff7ed' : '';
                link.style.borderLeft = overdue ? '4px solid #dc2626' : urgent ? '4px solid #ea580c' : '';
                link.style.color = overdue ? '#991b1b' : urgent ? '#9a3412' : '';
                link.classList.toggle('agenda-atrasado', overdue);
                link.classList.toggle('agenda-urgente', !overdue && urgent);
                link.title = summary || 'Nenhum retorno pendente para hoje';
                link.setAttribute('aria-label', `Agendamentos: ${data.total} pendente(s). ${summary}`);
            }
            if (badge) {
                badge.textContent = String(data.total);
                badge.style.backgroundColor = overdue ? '#dc2626' : '#b45309';
                badge.style.color = '#fff';
                badge.hidden = data.total === 0;
                badge.classList.toggle('agenda-badge-red', overdue);
                badge.classList.toggle('animate-pulse-red', overdue);
                badge.classList.toggle('agenda-badge-amber', !overdue);
            }
            if (notice) notice.textContent = summary;
        }
    }
    async function refresh() {
        if (inFlight || document.visibilityState === 'hidden') return;
        inFlight = true;
        try {
            const response = await fetch('/api/retornos/stats', { cache: 'no-store' });
            if (!response.ok) { showUnavailable(); return; }
            render(await response.json());
        } catch (error) {
            // Keep the last count and make the monitoring failure visible.
            showUnavailable();
        } finally {
            inFlight = false;
        }
    }
    const timer = setInterval(refresh, 30000);
    const options = { signal: controller.signal };
    document.addEventListener('visibilitychange', refresh, options);
    document.addEventListener('htmx:afterSwap', refresh, options);
    window.addEventListener('focus', refresh, options);
    window.__crmAgendaAlerts = { version, refresh, stop() { clearInterval(timer); controller.abort(); } };
    refresh();
})();
