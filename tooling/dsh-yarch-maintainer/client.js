/**
 * Browser half of the Yarch maintainer bundle: the Settings → Yarch dashboard.
 *
 * It registers one settings section and reads status/check reports from the Host bundle's
 * same-origin routes, so the page needs no session and adds no rows to a chat log. The Host
 * serves the data; this module only renders it.
 */
window.__ModuleLoader__.load({
  id: '@local/yarch-maintainer',
  factory(require) {
    const React = require('react')
    const h = React.createElement
    const NS = 'settings.yarch'
    const STATUS_PATH = '/api/yarch/status'
    const CHECK_PATH = '/api/yarch/check'

    const en = {
      title: 'Yarch',
      subtitle: 'Maintainer dashboard',
      refresh: 'Refresh',
      quick: 'Quick checks',
      full: 'All checks',
      loading: 'Reading the checkout…',
      running: 'Running checks…',
      empty: 'Load the yarch checkout to see its state and run the checks.',
      load: 'Load status',
      retry: 'Try again',
      checkout: 'Checkout',
      version: 'Version',
      branch: 'Branch',
      head: 'HEAD',
      tag: 'Tag',
      upstream: 'Upstream',
      dirty: 'Working tree',
      clean: 'clean',
      changed: 'changed',
      recent: 'Recent commits',
      contents: 'Contents',
      plugins: 'Plugins',
      themes: 'Themes',
      migrations: 'Migrations',
      registry: 'Registry',
      retired: 'retired',
      build: 'Build readiness',
      packages: 'Packages',
      isoBuild: 'ISO build',
      isoTest: 'ISO test',
      shellcheck: 'Shellcheck',
      available: 'available',
      missing: 'missing',
      unavailable: 'unavailable',
      lintOnly: 'missing (lint only)',
      artifacts: 'Artifacts',
      noneBuilt: 'nothing built yet',
      files: 'Changed files',
      checks: 'Checks',
      noChecks: 'No checks have run in this page yet.',
      none: 'none',
      notRun: 'not run',
      passed: 'passed',
      failed: 'failed',
      skipped: 'skipped',
      pass: 'PASS',
      fail: 'FAIL',
      skip: 'SKIP',
      details: 'Details',
      note: 'Read-only. The page asks the local Harness process; nothing is written to the checkout.',
      updated: 'Updated',
      ahead: 'ahead',
      behind: 'behind',
      via: 'via',
      allHint: 'All checks also runs the smoke and installer tests, about 40 seconds.',
    }

    const pt = {
      title: 'Yarch',
      subtitle: 'Painel do mantenedor',
      refresh: 'Atualizar',
      quick: 'Verificações rápidas',
      full: 'Todas as verificações',
      loading: 'Lendo o checkout…',
      running: 'Executando verificações…',
      empty: 'Carregue o checkout do yarch para ver o estado e rodar as verificações.',
      load: 'Carregar estado',
      retry: 'Tentar de novo',
      checkout: 'Checkout',
      version: 'Versão',
      branch: 'Branch',
      head: 'HEAD',
      tag: 'Tag',
      upstream: 'Upstream',
      dirty: 'Árvore de trabalho',
      clean: 'limpa',
      changed: 'alterados',
      recent: 'Commits recentes',
      contents: 'Conteúdo',
      plugins: 'Plugins',
      themes: 'Temas',
      migrations: 'Migrações',
      registry: 'Registro',
      retired: 'aposentados',
      build: 'Prontidão de build',
      packages: 'Pacotes',
      isoBuild: 'Build da ISO',
      isoTest: 'Teste da ISO',
      shellcheck: 'Shellcheck',
      available: 'disponível',
      missing: 'ausente',
      unavailable: 'indisponível',
      lintOnly: 'ausente (só lint)',
      artifacts: 'Artefatos',
      noneBuilt: 'nada construído ainda',
      files: 'Arquivos alterados',
      checks: 'Verificações',
      noChecks: 'Nenhuma verificação rodou nesta página ainda.',
      none: 'nenhum',
      notRun: 'não rodou',
      passed: 'passaram',
      failed: 'falharam',
      skipped: 'ignoradas',
      pass: 'PASSOU',
      fail: 'FALHOU',
      skip: 'IGNORADA',
      details: 'Detalhes',
      note: 'Somente leitura. A página consulta o processo local do Harness; nada é escrito no checkout.',
      updated: 'Atualizado',
      ahead: 'à frente',
      behind: 'atrás',
      via: 'via',
      allHint: 'Todas as verificações também rodam os testes smoke e installer, cerca de 40 segundos.',
    }

    const CSS = `
.yarch-maint { display: flex; flex-direction: column; gap: 16px; padding: 2px 0 28px; color: var(--dsw-alias-label-primary); }
.yarch-maint-head { display: flex; flex-wrap: wrap; align-items: flex-start; justify-content: space-between; gap: 12px; }
.yarch-maint-title { margin: 0; font-size: 16px; font-weight: 600; letter-spacing: .01em; }
.yarch-maint-sub { margin: 4px 0 0; font-size: 12px; color: var(--dsw-alias-label-secondary); word-break: break-all; }
.yarch-maint-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.yarch-maint-btn { appearance: none; border: 1px solid var(--dsw-alias-border-l2); background: var(--dsw-alias-bg-layer-1); color: var(--dsw-alias-label-primary); border-radius: 7px; padding: 6px 11px; font: inherit; font-size: 12px; line-height: 1.3; cursor: pointer; }
.yarch-maint-btn:hover:not(:disabled) { background: var(--dsw-alias-bg-layer-2); }
.yarch-maint-btn:disabled { opacity: .55; cursor: default; }
.yarch-maint-btn:focus-visible { outline: 2px solid var(--dsw-alias-brand-primary); outline-offset: 2px; }
.yarch-maint-btn.primary { border-color: var(--dsw-alias-brand-primary); color: var(--dsw-alias-brand-primary); }
.yarch-maint-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; }
.yarch-maint-card { border: 1px solid var(--dsw-alias-border-l1); background: var(--dsw-alias-bg-layer-1); border-radius: 10px; padding: 13px 14px; min-width: 0; }
.yarch-maint-card-title { margin: 0 0 8px; font-size: 12px; font-weight: 600; letter-spacing: .04em; text-transform: uppercase; color: var(--dsw-alias-label-secondary); }
.yarch-maint-row { display: flex; justify-content: space-between; gap: 12px; padding: 3px 0; font-size: 12.5px; }
.yarch-maint-label { color: var(--dsw-alias-label-secondary); white-space: nowrap; }
.yarch-maint-value { text-align: right; overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
.yarch-maint-mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 11.5px; }
.yarch-maint-stats { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.yarch-maint-stat { border: 1px solid var(--dsw-alias-border-l1); border-radius: 8px; padding: 8px 9px; }
.yarch-maint-stat-value { font-size: 19px; font-weight: 600; line-height: 1.1; font-variant-numeric: tabular-nums; }
.yarch-maint-stat-label { margin-top: 3px; font-size: 11px; color: var(--dsw-alias-label-secondary); }
.yarch-maint-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 5px; }
.yarch-maint-list li { display: flex; gap: 8px; min-width: 0; font-size: 11.5px; }
.yarch-maint-list .sha { color: var(--dsw-alias-label-secondary); flex: none; }
.yarch-maint-list .subject { flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.yarch-maint-list .when { color: var(--dsw-alias-label-secondary); flex: none; }
.yarch-maint-changed { display: flex; flex-direction: column; gap: 2px; max-height: 180px; overflow: auto; }
.yarch-maint-error { border: 1px solid var(--dsw-alias-state-error-primary); border-radius: 9px; padding: 10px 12px; font-size: 12.5px; background: var(--dsw-alias-bg-layer-1); display: flex; gap: 10px; align-items: flex-start; justify-content: space-between; }
.yarch-maint-error-text { overflow-wrap: anywhere; }
.yarch-maint-empty { border: 1px dashed var(--dsw-alias-border-l2); border-radius: 10px; padding: 22px; text-align: center; color: var(--dsw-alias-label-secondary); font-size: 12.5px; }
.yarch-maint-progress { font-size: 12.5px; color: var(--dsw-alias-label-secondary); }
.yarch-maint-check { border-top: 1px solid var(--dsw-alias-border-l1); padding: 8px 0 2px; }
.yarch-maint-check:first-of-type { border-top: 0; padding-top: 2px; }
.yarch-maint-check-head { display: flex; align-items: center; gap: 8px; font-size: 12.5px; min-width: 0; }
.yarch-maint-check-name { flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.yarch-maint-check-time { color: var(--dsw-alias-label-secondary); font-size: 11.5px; flex: none; font-variant-numeric: tabular-nums; }
.yarch-maint-badge { flex: none; font-size: 10.5px; font-weight: 700; letter-spacing: .05em; padding: 2px 6px; border-radius: 999px; border: 1px solid currentColor; }
.yarch-maint-pass { color: var(--dsw-alias-state-success-primary); }
.yarch-maint-warn { color: var(--dsw-alias-state-warn-primary); }
.yarch-maint-fail { color: var(--dsw-alias-state-error-primary); }
.yarch-maint-skip { color: var(--dsw-alias-label-secondary); }
.yarch-maint-summary { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 8px; font-size: 12px; }
.yarch-maint-summary .verdict { font-weight: 700; letter-spacing: .04em; font-size: 11px; }
.yarch-maint-summary .muted { color: var(--dsw-alias-label-secondary); }
.yarch-maint-details { margin: 6px 0 0; }
.yarch-maint-details summary { cursor: pointer; font-size: 11.5px; color: var(--dsw-alias-label-secondary); }
.yarch-maint-pre { margin: 6px 0 0; padding: 8px 9px; border-radius: 6px; background: var(--dsw-alias-bg-base); border: 1px solid var(--dsw-alias-border-l1); white-space: pre-wrap; overflow-wrap: anywhere; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 11px; line-height: 1.45; max-height: 220px; overflow: auto; }
.yarch-maint-note { font-size: 11.5px; color: var(--dsw-alias-label-secondary); }
.yarch-maint-artifact + .yarch-maint-artifact { margin-top: 9px; }
.yarch-maint-artifact-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.yarch-maint-grid .yarch-maint-note { margin-top: 7px; }
@media (max-width: 560px) {
  .yarch-maint-head { flex-direction: column; }
  .yarch-maint-grid { grid-template-columns: minmax(0, 1fr); }
}
`

    let cachedStatus
    let cachedReport
    let cachedStatusAt = 0
    let cachedReportAt = 0

    function callApi(path, body) {
      return fetch(path, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify(body ?? {}),
        credentials: 'same-origin',
      }).then(async (response) => {
        const text = await response.text()
        let data
        try {
          data = JSON.parse(text)
        } catch {
          throw new Error(text.trim().slice(0, 300) || `request failed (${response.status})`)
        }
        if (!response.ok || data.ok === false) throw new Error(data.error || `request failed (${response.status})`)
        return data
      })
    }

    function humanBytes(bytes) {
      if (!Number.isFinite(bytes)) return '?'
      const units = ['B', 'KiB', 'MiB', 'GiB', 'TiB']
      let value = bytes
      let unit = 0
      while (value >= 1024 && unit < units.length - 1) {
        value /= 1024
        unit += 1
      }
      return `${value >= 10 || unit === 0 ? Math.round(value) : value.toFixed(1)} ${units[unit]}`
    }

    function when(ms) {
      if (!Number.isFinite(ms)) return ''
      try {
        return new Date(ms).toLocaleString()
      } catch {
        return ''
      }
    }

    function row(label, value) {
      return h('div', { className: 'yarch-maint-row' },
        h('span', { className: 'yarch-maint-label' }, label),
        h('span', { className: 'yarch-maint-value' }, value))
    }

    function card(title, ...children) {
      return h('div', { className: 'yarch-maint-card' },
        h('h3', { className: 'yarch-maint-card-title' }, title),
        ...children)
    }

    function stat(value, label) {
      return h('div', { className: 'yarch-maint-stat' },
        h('div', { className: 'yarch-maint-stat-value' }, value),
        h('div', { className: 'yarch-maint-stat-label' }, label))
    }

    function checkBadge(t, status) {
      const label = status === 'pass' ? t('pass') : status === 'fail' ? t('fail') : t('skip')
      return h('span', { className: `yarch-maint-badge yarch-maint-${status}` }, label)
    }

    function clock(ms) {
      if (!Number.isFinite(ms) || ms <= 0) return ''
      try {
        return new Date(ms).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
      } catch {
        return ''
      }
    }

    function shortDate(ms) {
      if (!Number.isFinite(ms)) return ''
      try {
        return new Date(ms).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })
      } catch {
        return ''
      }
    }

    function artifact(name, meta) {
      return h('div', { className: 'yarch-maint-artifact' },
        h('div', { className: 'yarch-maint-artifact-name yarch-maint-mono', title: name }, name),
        h('div', { className: 'yarch-maint-note' }, meta))
    }

    function YarchIcon() {
      return h('svg', {
        viewBox: '0 0 16 16', width: 16, height: 16, 'aria-hidden': true, focusable: 'false',
        style: { display: 'block' },
      },
      h('path', { d: 'M3 4.5 6.5 8 3 11.5', fill: 'none', stroke: 'currentColor', strokeWidth: 2, strokeLinecap: 'round', strokeLinejoin: 'round' }),
      h('path', { d: 'M8.5 11.5H13', stroke: 'currentColor', strokeWidth: 2, strokeLinecap: 'round' }))
    }

    function YarchSection(props) {
      const t = typeof props.t === 'function' ? props.t : (key) => key
      const [status, setStatus] = React.useState(cachedStatus)
      const [report, setReport] = React.useState(cachedReport)
      const [statusAt, setStatusAt] = React.useState(cachedStatusAt)
      const [reportAt, setReportAt] = React.useState(cachedReportAt)
      const [busy, setBusy] = React.useState(null)
      const [error, setError] = React.useState(null)
      const alive = React.useRef(true)

      React.useEffect(() => () => { alive.current = false }, [])

      const refresh = React.useCallback(async () => {
        setBusy('status')
        setError(null)
        try {
          const data = await callApi(STATUS_PATH)
          if (!alive.current) return
          cachedStatus = data.status
          cachedStatusAt = Date.now()
          setStatus(data.status)
          setStatusAt(cachedStatusAt)
        } catch (failure) {
          if (alive.current) setError({ message: failure.message, action: { kind: 'status' } })
        } finally {
          if (alive.current) setBusy(null)
        }
      }, [])

      React.useEffect(() => {
        void refresh()
      }, [refresh])

      const runCheck = React.useCallback(async (scope) => {
        setBusy(scope)
        setError(null)
        try {
          const data = await callApi(CHECK_PATH, { scope })
          if (!alive.current) return
          cachedReport = data.report
          cachedReportAt = Date.now()
          setReport(data.report)
          setReportAt(cachedReportAt)
        } catch (failure) {
          if (alive.current) setError({ message: failure.message, action: { kind: 'check', scope } })
        } finally {
          if (alive.current) setBusy(null)
        }
      }, [])

      const retry = () => {
        const action = error && error.action
        setError(null)
        if (action && action.kind === 'check') void runCheck(action.scope)
        else void refresh()
      }

      const actions = h('div', { className: 'yarch-maint-actions' },
        h('button', { type: 'button', className: 'yarch-maint-btn', disabled: busy !== null, onClick: refresh }, t('refresh')),
        h('button', { type: 'button', className: 'yarch-maint-btn primary', disabled: busy !== null, onClick: () => void runCheck('quick') }, t('quick')),
        h('button', { type: 'button', className: 'yarch-maint-btn', disabled: busy !== null, title: t('allHint'), onClick: () => void runCheck('all') }, t('full')))

      const header = h('header', { className: 'yarch-maint-head' },
        h('div', null,
          h('h2', { className: 'yarch-maint-title' }, t('title')),
          h('p', { className: 'yarch-maint-sub' }, status ? status.repo : t('subtitle'))),
        actions)

      const statusProgress = busy === 'status'
        ? h('div', { className: 'yarch-maint-progress', role: 'status' }, t('loading'))
        : null
      const errorBanner = error
        ? h('div', { className: 'yarch-maint-error', role: 'alert' },
            h('span', { className: 'yarch-maint-error-text' }, error.message),
            h('button', { type: 'button', className: 'yarch-maint-btn', disabled: busy !== null, onClick: retry }, t('retry')))
        : null

      let body
      if (!status) {
        body = busy || error
          ? null
          : h('div', { className: 'yarch-maint-empty' },
              h('p', null, t('empty')),
              h('button', { type: 'button', className: 'yarch-maint-btn primary', disabled: busy !== null, onClick: refresh }, t('load')))
      } else {
        const checkProgress = busy === 'quick' || busy === 'all'
          ? h('div', { className: 'yarch-maint-progress', role: 'status' }, t('running'))
          : null
        const tree = status.changed.length === 0
          ? h('span', { className: 'yarch-maint-pass' }, t('clean'))
          : h('span', { className: 'yarch-maint-warn' }, `${status.changed.length} ${t('changed')}`)
        const upstream = status.upstream
          ? `${status.upstream.name} · ${status.upstream.ahead ?? '?'} ${t('ahead')} · ${status.upstream.behind ?? '?'} ${t('behind')}`
          : t('none')
        const checkout = card(t('checkout'),
          row(t('version'), status.version || '—'),
          row(t('branch'), status.branch || '—'),
          row(t('head'), h('span', { className: 'yarch-maint-mono' }, status.head || '—')),
          ...(status.tag ? [row(t('tag'), status.tag)] : []),
          row(t('upstream'), upstream),
          row(t('dirty'), tree),
          statusAt ? h('div', { className: 'yarch-maint-note' }, `${t('updated')} ${clock(statusAt)}`) : null)
        const commits = card(t('recent'),
          h('ul', { className: 'yarch-maint-list' },
            ...(status.recent.length === 0
              ? [h('li', { className: 'yarch-maint-list-empty' }, t('none'))]
              : status.recent.map((commit) => h('li', { key: commit.sha },
                  h('span', { className: 'sha yarch-maint-mono' }, commit.sha),
                  h('span', { className: 'subject', title: commit.subject }, commit.subject),
                  h('span', { className: 'when' }, commit.when))))))
        const contents = card(t('contents'),
          h('div', { className: 'yarch-maint-stats' },
            stat(status.counts.plugins, t('plugins')),
            stat(status.counts.themes, t('themes')),
            stat(status.counts.migrations, t('migrations')),
            stat(status.counts.registry, t('registry'))),
          status.counts.retired > 0
            ? h('div', { className: 'yarch-maint-row' }, h('span', { className: 'yarch-maint-label' }, `${status.counts.retired} ${t('retired')}`))
            : null)
        const readiness = status.readiness
        const build = card(t('build'),
          row(t('packages'), readiness.packages || h('span', { className: 'yarch-maint-fail' }, t('unavailable'))),
          row(t('isoBuild'), readiness.isoBuild ? `${t('via')} ${readiness.isoBuild}` : h('span', { className: 'yarch-maint-fail' }, t('unavailable'))),
          row(t('isoTest'), readiness.isoTest ? t('available') : h('span', { className: 'yarch-maint-fail' }, t('missing'))),
          row(t('shellcheck'), readiness.shellcheck ? t('available') : h('span', { className: 'yarch-maint-warn' }, t('lintOnly'))))
        const iso = status.artifacts.iso
        const packages = status.artifacts.packages
        const artifacts = card(t('artifacts'),
          ...(iso ? [artifact(iso.file, `${humanBytes(iso.size)} · ${shortDate(iso.mtime)}`)] : []),
          ...(packages ? [artifact(packages.file, `${packages.count} ${t('packages')} · ${shortDate(packages.mtime)}`)] : []),
          !iso && !packages ? h('div', { className: 'yarch-maint-note' }, t('noneBuilt')) : null)

        const changed = status.changed.length > 0
          ? card(t('files'),
              h('div', { className: 'yarch-maint-changed yarch-maint-mono' },
                ...status.changed.slice(0, 14).map((line, index) => h('div', { key: index }, line)),
                ...(status.changed.length > 14 ? [h('div', { className: 'yarch-maint-note' }, `+${status.changed.length - 14}`)] : [])))
          : null

        let checks
        if (report) {
          const summary = report.summary ?? {}
          const detailLines = (check) => (check.detail || '').split('\n').slice(0, 14).join('\n')
          checks = card(t('checks'),
            checkProgress,
            h('div', { className: 'yarch-maint-summary', 'aria-live': 'polite' },
              h('span', { className: `verdict ${report.ok ? 'yarch-maint-pass' : 'yarch-maint-fail'}` }, report.ok ? t('pass') : t('fail')),
              h('span', { className: 'muted' }, `${report.scope} · ${summary.passed ?? 0} ${t('passed')} · ${summary.failed ?? 0} ${t('failed')}${summary.skipped ? ` · ${summary.skipped} ${t('skipped')}` : ''}`),
              h('span', { className: 'muted' }, `${report.duration_s}s`),
              reportAt ? h('span', { className: 'muted' }, clock(reportAt)) : null),
            ...report.checks.map((check) => h('div', { key: check.name, className: 'yarch-maint-check' },
              h('div', { className: 'yarch-maint-check-head' },
                checkBadge(t, check.status),
                h('span', { className: 'yarch-maint-check-name yarch-maint-mono' }, check.name),
                h('span', { className: 'yarch-maint-check-time' }, `${check.duration_s}s`)),
              check.detail
                ? check.status === 'fail'
                  ? h('pre', { className: 'yarch-maint-pre' }, detailLines(check))
                  : h('details', { className: 'yarch-maint-details' },
                      h('summary', null, t('details')),
                      h('pre', { className: 'yarch-maint-pre' }, detailLines(check)))
                : null)))
        } else {
          checks = card(t('checks'),
            checkProgress,
            h('div', { className: 'yarch-maint-note' }, t('noChecks')),
            h('div', { className: 'yarch-maint-actions' },
              h('button', { type: 'button', className: 'yarch-maint-btn primary', disabled: busy !== null, onClick: () => void runCheck('quick') }, t('quick'))),
            h('div', { className: 'yarch-maint-note' }, t('allHint')))
        }

        body = h(React.Fragment, null,
          h('div', { className: 'yarch-maint-grid' }, checkout, contents, build, artifacts),
          commits,
          changed,
          checks,
          h('div', { className: 'yarch-maint-note' }, t('note')))
      }

      return h('section', {
        className: 'yarch-maint',
        'aria-label': t('title'),
        'aria-busy': busy !== null ? 'true' : 'false',
      },
      h('style', null, CSS),
      header,
      statusProgress,
      errorBanner,
      body)
    }

    return {
      inject: ['slots', 'locale'],
      apply(ctx) {
        ctx.effect(() => ctx.locale.register(NS, { en, pt }), 'yarch-maintainer: dashboard dictionaries')
        const t = ctx.locale.bind(NS)
        ctx.effect(() => ctx.slots.inject('settings.section', () => ctx.slots.register({
          name: 'settings.section',
          id: 'yarch',
          order: 18,
          label: () => t('title'),
          locale: NS,
        }, YarchSection)), 'yarch-maintainer: settings section')
        ctx.effect(() => ctx.slots.inject('settings.section.icon', () => ctx.slots.register({
          name: 'settings.section.icon',
          id: 'yarch',
        }, YarchIcon)), 'yarch-maintainer: settings icon')
      },
    }
  },
})
