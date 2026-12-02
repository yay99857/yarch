/**
 * Host half of the Yarch maintainer bundle: model-facing tools for the yarch distribution
 * checkout. Every tool is read-only except yarch_scaffold, which refuses to overwrite.
 */
import { execFile } from 'node:child_process'
import { promisify } from 'node:util'
import { copyFile, mkdir, readFile, readdir, stat, writeFile, chmod, access } from 'node:fs/promises'
import { constants } from 'node:fs'
import { fileURLToPath } from 'node:url'
import path from 'node:path'
import os from 'node:os'

const execFileAsync = promisify(execFile)
const PLUGIN_ROOT = path.dirname(fileURLToPath(import.meta.url))
const CHECKER = path.join(PLUGIN_ROOT, 'scripts', 'yarch_check.py')
const GUIDE = path.join(PLUGIN_ROOT, 'docs', 'MAINTAINER.md')

export const name = 'yarch-maintainer'
export const inject = ['tools']

const TEXT_OUTPUT = {
  schema: {
    type: 'object',
    additionalProperties: false,
    properties: { text: { type: 'string' } },
    required: ['text'],
  },
  render: (_args, value) => [{ type: 'text', text: value.text }],
}

const REPO_PARAM = {
  type: 'string',
  description: 'Path inside the yarch checkout. Defaults to $YARCH_REPO or the nearest checkout above the working directory.',
}

// --------------------------------------------------------------------------- helpers

function expandHome(value) {
  if (value === '~') return os.homedir()
  if (value.startsWith('~/')) return path.join(os.homedir(), value.slice(2))
  return value
}

async function isCheckout(dir) {
  return Promise.all([
    access(path.join(dir, 'bin', 'yarch'), constants.R_OK),
    access(path.join(dir, 'version'), constants.R_OK),
    access(path.join(dir, 'docs', 'ARCHITECTURE.md'), constants.R_OK),
  ]).then(() => true, () => false)
}

async function findCheckout(start) {
  if (typeof start !== 'string' || start.trim() === '') return undefined
  let dir = path.resolve(expandHome(start))
  for (let depth = 0; depth < 12; depth += 1) {
    if (await isCheckout(dir)) return dir
    const parent = path.dirname(dir)
    if (parent === dir) break
    dir = parent
  }
  return undefined
}

function notACheckout(value) {
  return new Error(`${value} is not a yarch checkout (it needs bin/yarch, version and docs/ARCHITECTURE.md)`)
}

async function resolveRepo(explicit) {
  if (typeof explicit === 'string' && explicit.trim() !== '') {
    const found = await findCheckout(explicit)
    if (!found) throw notACheckout(`repo "${explicit}"`)
    return found
  }
  if (process.env.YARCH_REPO) {
    const found = await findCheckout(process.env.YARCH_REPO)
    if (!found) throw notACheckout(`YARCH_REPO="${process.env.YARCH_REPO}"`)
    return found
  }
  for (const candidate of [process.cwd(), path.join(os.homedir(), 'www', 'yarch'), path.join(os.homedir(), '.local', 'share', 'yarch')]) {
    const found = await findCheckout(candidate)
    if (found) return found
  }
  throw new Error('no yarch checkout found; pass repo with the path of a checkout containing bin/yarch')
}

async function run(command, args, options = {}) {
  try {
    const { stdout, stderr } = await execFileAsync(command, args, {
      cwd: options.cwd,
      timeout: options.timeout ?? 30_000,
      maxBuffer: options.maxBuffer ?? 8 * 1024 * 1024,
      env: process.env,
    })
    return { code: 0, stdout: String(stdout), stderr: String(stderr) }
  } catch (error) {
    return {
      code: typeof error.code === 'number' ? error.code : -1,
      stdout: String(error.stdout ?? ''),
      stderr: String(error.stderr ?? error.message ?? ''),
    }
  }
}

function tail(text, limit) {
  const value = String(text ?? '').trim()
  return value.length > limit ? `...${value.slice(-limit)}` : value
}

async function readJson(file) {
  try {
    return JSON.parse(await readFile(file, 'utf8'))
  } catch {
    return undefined
  }
}

async function listDirs(dir) {
  try {
    return (await readdir(dir, { withFileTypes: true })).filter((e) => e.isDirectory()).map((e) => e.name)
  } catch {
    return []
  }
}

async function exists(file) {
  return access(file).then(() => true, () => false)
}

function humanBytes(bytes) {
  const units = ['B', 'KiB', 'MiB', 'GiB', 'TiB']
  let value = bytes
  let unit = 0
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024
    unit += 1
  }
  return `${value >= 10 || unit === 0 ? Math.round(value) : value.toFixed(1)} ${units[unit]}`
}

function humanAge(ms) {
  const seconds = Math.max(0, Math.round((Date.now() - ms) / 1000))
  if (seconds < 60) return `${seconds}s ago`
  const minutes = Math.round(seconds / 60)
  if (minutes < 60) return `${minutes}m ago`
  const hours = Math.round(minutes / 60)
  if (hours < 48) return `${hours}h ago`
  return `${Math.round(hours / 24)}d ago`
}

function truncate(text, limit = 12_000) {
  return text.length > limit ? `${text.slice(0, limit)}\n... (truncated)` : text
}

// --------------------------------------------------------------------------- status

async function collectStatus(repo) {
  const git = (args) => run('git', ['-C', repo, ...args], { timeout: 15_000 })
  const [branch, head, described, status, upstreamName, divergence, log] = await Promise.all([
    git(['branch', '--show-current']),
    git(['rev-parse', '--short', 'HEAD']),
    git(['describe', '--tags', '--abbrev=0', '--match', 'v*']),
    git(['status', '--porcelain']),
    git(['rev-parse', '--abbrev-ref', '--symbolic-full-name', '@{upstream}']),
    git(['rev-list', '--left-right', '--count', 'HEAD...@{upstream}']),
    git(['log', '-5', '--pretty=format:%h|%s|%cr']),
  ])
  const version = (await readFile(path.join(repo, 'version'), 'utf8').catch(() => '')).trim()
  const registry = await readJson(path.join(repo, 'registry', 'registry.json'))
  const [pluginNames, themeNames] = await Promise.all([
    listDirs(path.join(repo, 'plugins')),
    listDirs(path.join(repo, 'themes')),
  ])
  const pluginCount = (await Promise.all(pluginNames.map((n) => exists(path.join(repo, 'plugins', n, 'plugin.toml'))))).filter(Boolean).length
  const themeCount = (await Promise.all(themeNames.map((n) => exists(path.join(repo, 'themes', n, 'theme.toml'))))).filter(Boolean).length
  let migrationCount = 0
  try {
    migrationCount = (await readdir(path.join(repo, 'migrations'))).filter((n) => /^\d{10}\.sh$/.test(n)).length
  } catch { /* no migrations directory */ }

  const tools = {}
  const probe = ['python3', 'git', 'shellcheck', 'podman', 'docker', 'makepkg', 'mkarchiso', 'qemu-system-x86_64', 'jq', 'curl']
  const probes = await Promise.all(probe.map(async (tool) => {
    const result = await run('bash', ['-c', `command -v ${tool}`], { timeout: 5000 })
    return [tool, result.code === 0 ? result.stdout.trim() : undefined]
  }))
  for (const [tool, found] of probes) tools[tool] = found

  let iso
  try {
    const files = (await readdir(path.join(repo, 'iso', 'out'))).filter((f) => f.endsWith('.iso'))
    if (files.length > 0) {
      const stats = await Promise.all(files.map(async (f) => ({ file: f, ...(await stat(path.join(repo, 'iso', 'out', f))) })))
      const newest = stats.sort((a, b) => b.mtimeMs - a.mtimeMs)[0]
      iso = { ...newest, count: files.length }
    }
  } catch { /* no ISO output */ }

  let packages
  try {
    const files = (await readdir(path.join(repo, 'pkg', 'out'))).filter((f) => f.endsWith('.pkg.tar.zst'))
    if (files.length > 0) {
      const stats = await Promise.all(files.map(async (f) => ({ file: f, ...(await stat(path.join(repo, 'pkg', 'out', f))) })))
      const newest = stats.sort((a, b) => b.mtimeMs - a.mtimeMs)[0]
      packages = { ...newest, count: files.length }
    }
  } catch { /* no package output */ }

  return { branch: branch.stdout.trim(), head: head.stdout.trim(), tag: described.stdout.trim(), status, upstream: upstreamName.stdout.trim(), divergence: divergence.stdout.trim(), log: log.stdout.trim(), version, registry, pluginCount, themeCount, migrationCount, tools, iso, packages }
}

function formatStatus(repo, status) {
  const lines = [`Yarch checkout: ${repo}`]
  const version = status.version || 'unknown'
  const branch = status.branch || `detached at ${status.head || 'unknown'}`
  lines.push(`version ${version} · ${branch}${status.head ? ` · HEAD ${status.head}` : ''}${status.tag ? ` · tag ${status.tag}` : ''}`)

  const changed = status.status.stdout.trim() ? status.status.stdout.trim().split('\n') : []
  if (changed.length === 0) {
    lines.push('working tree: clean')
  } else {
    lines.push(`working tree: ${changed.length} changed`)
    for (const line of changed.slice(0, 10)) lines.push(`  ${line}`)
    if (changed.length > 10) lines.push(`  ... ${changed.length - 10} more`)
  }

  if (status.upstream) {
    const match = /^(\d+)\s+(\d+)$/.exec(status.divergence.trim())
    const [ahead, behind] = match ? [match[1], match[2]] : ['?', '?']
    lines.push(`upstream: ${status.upstream} (${ahead} ahead, ${behind} behind)`)
  } else {
    lines.push('upstream: none')
  }

  const commits = status.log.trim() ? status.log.trim().split('\n') : []
  if (commits.length > 0) {
    lines.push('recent commits:')
    for (const commit of commits) {
      const [sha, subject, when] = commit.split('|')
      lines.push(`  ${sha} ${subject} (${when})`)
    }
  }

  const registry = status.registry
  const registryText = registry && Array.isArray(registry.plugins)
    ? `${registry.plugins.length} registry entries${Array.isArray(registry.retired) && registry.retired.length ? `, ${registry.retired.length} retired` : ''}`
    : 'no registry.json'
  lines.push(`counts: ${status.pluginCount} built-in plugins · ${status.themeCount} themes · ${status.migrationCount} migrations · ${registryText}`)

  const have = (tool) => Boolean(status.tools[tool])
  const checks = ['python3', 'git', 'jq', 'curl'].filter(have)
  lines.push(`checks: ${checks.length > 0 ? checks.join(', ') : 'none found'}${have('shellcheck') ? '' : ' · shellcheck missing (lint only)'}`)
  const engine = ['podman', 'docker'].filter(have)
  const packages = have('makepkg') ? 'makepkg (native)' : (engine.length > 0 ? `${engine[0]} container` : 'unavailable')
  const iso = engine.length > 0 ? `build via ${engine[0]}${have('qemu-system-x86_64') ? ', test via qemu' : ''}` : 'build unavailable (needs docker or podman)'
  lines.push(`builds: packages ${packages} · ISO ${iso}`)

  const artifacts = []
  if (status.iso) artifacts.push(`ISO iso/out/${status.iso.file} (${humanBytes(status.iso.size)}, ${humanAge(status.iso.mtimeMs)})`)
  if (status.packages) artifacts.push(`${status.packages.count} packages in pkg/out (newest ${status.packages.file.split('/').pop()}, ${humanAge(status.packages.mtimeMs)})`)
  lines.push(`artifacts: ${artifacts.length > 0 ? artifacts.join(' · ') : 'none built yet'}`)
  return lines.join('\n')
}

// --------------------------------------------------------------------------- shared operations

/** Structured view of one checkout status; formatStatus renders the same facts as text. */
function statusPayload(repo, status) {
  const changed = status.status.stdout.trim() ? status.status.stdout.trim().split('\n') : []
  const divergence = /^(\d+)\s+(\d+)$/.exec(status.divergence.trim())
  const upstream = status.upstream
    ? {
        name: status.upstream,
        ahead: divergence ? Number(divergence[1]) : null,
        behind: divergence ? Number(divergence[2]) : null,
      }
    : null
  const recent = status.log.trim()
    ? status.log.trim().split('\n').map((line) => {
        const [sha, subject, when] = line.split('|')
        return { sha, subject, when }
      })
    : []
  const registry = status.registry && Array.isArray(status.registry.plugins)
    ? {
        entries: status.registry.plugins.length,
        retired: Array.isArray(status.registry.retired) ? status.registry.retired.length : 0,
      }
    : { entries: 0, retired: 0 }
  const engine = ['podman', 'docker'].filter((tool) => Boolean(status.tools[tool]))
  return {
    repo,
    version: status.version,
    branch: status.branch || null,
    head: status.head || null,
    tag: status.tag || null,
    changed,
    upstream,
    recent,
    counts: {
      plugins: status.pluginCount,
      themes: status.themeCount,
      migrations: status.migrationCount,
      registry: registry.entries,
      retired: registry.retired,
    },
    tools: status.tools,
    readiness: {
      packages: status.tools.makepkg ? 'makepkg (native)' : (engine.length > 0 ? `${engine[0]} container` : null),
      isoBuild: engine.length > 0 ? engine[0] : null,
      isoTest: Boolean(status.tools['qemu-system-x86_64']),
      shellcheck: Boolean(status.tools.shellcheck),
    },
    artifacts: {
      iso: status.iso ? { file: status.iso.file, size: status.iso.size, mtime: status.iso.mtimeMs } : null,
      packages: status.packages ? { count: status.packages.count, file: status.packages.file, mtime: status.packages.mtimeMs } : null,
    },
    text: formatStatus(repo, status),
  }
}

async function statusResult(repo) {
  const status = await collectStatus(repo)
  return { status, payload: statusPayload(repo, status) }
}

async function checkResult(repo, scope, online) {
  const report = await runChecker(repo, ['--scope', scope, ...(online ? ['--online'] : [])], checkerTimeout(scope, online))
  return { report, text: formatCheckReport(report) }
}

// --------------------------------------------------------------------------- checks

function checkerTimeout(scope, online) {
  if (scope === 'quick') return online ? 300_000 : 120_000
  if (scope === 'registry') return online ? 600_000 : 180_000
  if (scope === 'all') return 1_500_000
  return 900_000
}

async function runChecker(repo, args, timeoutMs) {
  const result = await run(process.env.YARCH_PYTHON || 'python3', [CHECKER, '--repo', repo, ...args, '--json'], {
    timeout: timeoutMs,
    maxBuffer: 8 * 1024 * 1024,
  })
  const text = result.stdout.trim() || result.stderr.trim()
  try {
    return JSON.parse(result.stdout)
  } catch {
    throw new Error(`yarch check could not run: ${tail(text || 'no output', 1500)}`)
  }
}

function formatCheckReport(report) {
  const { scope, ok, duration_s: duration, checks = [], summary = {} } = report
  const headline = `yarch check (${scope}) on ${report.repo}: ${ok ? 'PASS' : 'FAIL'} — ${summary.passed ?? 0} passed, ${summary.failed ?? 0} failed${summary.skipped ? `, ${summary.skipped} skipped` : ''} in ${duration}s`
  const lines = [headline]
  for (const check of checks) {
    const label = check.status === 'pass' ? 'PASS' : check.status === 'fail' ? 'FAIL' : 'SKIP'
    lines.push(`${label} ${check.name} (${check.duration_s}s)`)
    if (check.detail) {
      const detail = check.detail.split('\n')
      for (const line of detail.slice(0, 12)) lines.push(`  ${line}`)
      if (detail.length > 12) lines.push(`  ... ${detail.length - 12} more lines`)
    }
  }
  return truncate(lines.join('\n'))
}

// --------------------------------------------------------------------------- scaffolding

function validName(value) {
  return typeof value === 'string' && /^[a-z0-9][a-z0-9_-]*$/.test(value)
}

function pluginToml({ name, description, bar, slot, withBar, withScript }) {
  const text = String(description ?? '').trim() || name
  const escaped = text.replace(/\\/g, '\\\\').replace(/"/g, '\\"').replace(/\n/g, ' ')
  const lines = [`description = "${escaped}"`]
  if (withScript && withBar) lines.push('packages = ["jq"]   # the generated script formats JSON with jq')
  else lines.push('# packages = ["jq"]   # pacman packages the plugin needs')
  if (withScript) lines.push(`bin = ["${name}"]`)
  if (withBar) {
    lines.push('')
    lines.push('[[waybar]]')
    lines.push(`bar = "${bar}"`)
    lines.push(`slot = "${slot}"`)
    lines.push(`module = "custom/${name}"`)
  }
  return `${lines.join('\n')}\n`
}

function bashDoubleQuoted(text) {
  return String(text).replace(/\\/g, '\\\\').replace(/"/g, '\\"').replace(/\$/g, '\\$').replace(/`/g, '\\`').replace(/\n/g, ' ')
}

function pluginScript(name, description, withBar) {
  const text = bashDoubleQuoted(String(description ?? '').trim() || name)
  if (withBar) {
    return `#!/usr/bin/env bash
# ${name}: ${text} -- prints one waybar JSON line.
set -euo pipefail
jq -cn --arg text "${name}" --arg tooltip "${text}" '{text: $text, tooltip: $tooltip, class: "ok"}'
`
  }
  return `#!/usr/bin/env bash
# ${name}: ${text}
set -euo pipefail
printf '%s\\n' "${name}"
`
}

function checkerCommand(repo) {
  const relative = path.relative(repo, CHECKER)
  const target = relative.startsWith('..') ? CHECKER : relative
  return `python3 ${JSON.stringify(target)} --repo ${JSON.stringify(repo)} --scope quick`
}

async function scaffoldPlugin(repo, options) {
  const { name, description, bar, slot, withBar, withScript, force, dryRun } = options
  if (!validName(name)) throw new Error('plugin name: use lowercase letters, digits, "-" and "_"')
  if (!['main', 'desktop'].includes(bar)) throw new Error(`bar: expected "main" or "desktop", got "${bar}"`)
  if (!['left', 'center', 'right'].includes(slot)) throw new Error(`slot: expected left, center or right, got "${slot}"`)
  const target = path.join(repo, 'plugins', name)
  const relative = path.relative(repo, target)
  if (await exists(target) && !force) {
    throw new Error(`${relative} already exists; pass force to overwrite its files`)
  }
  const files = { 'plugin.toml': pluginToml({ name, description, bar, slot, withBar, withScript }) }
  if (withBar) {
    files['waybar.jsonc'] = `// waybar module for ${name}. @plugin@ is replaced by this plugin's directory.
{
  "custom/${name}": {
    "exec": "@plugin@/bin/${name}",
    "return-type": "json",
    "interval": 60
  }
}
`
    files['waybar.css'] = `#custom-${name} {
  padding: 0 9px;
  color: @text_dim;
}
`
  }
  if (withScript) files[`bin/${name}`] = pluginScript(name, description, withBar)

  if (!dryRun) {
    await mkdir(path.join(target, 'bin'), { recursive: true })
    for (const [file, content] of Object.entries(files)) {
      const destination = path.join(target, file)
      await mkdir(path.dirname(destination), { recursive: true })
      await writeFile(destination, content)
      if (file.startsWith('bin/')) await chmod(destination, 0o755)
    }
  }
  const list = Object.keys(files).map((file) => `  ${relative}/${file}`).join('\n')
  const lines = [dryRun ? `Would create built-in plugin ${relative}:` : `Created built-in plugin ${relative}:`, list, 'Next:']
  if (dryRun) {
    lines.push('  rerun with dry_run false to write these files (their contents follow docs/plugins.md)')
    lines.push(`  ${checkerCommand(repo)}`)
  } else {
    lines.push(`  yarch dev plugin add ${name}      # try it in a throwaway config`)
    lines.push(`  ${checkerCommand(repo)}`)
    lines.push('  docs/plugins.md is the full contract; add hypr.lua for binds and rules')
  }
  return lines.join('\n')
}

async function scaffoldTheme(repo, options) {
  const { name, description, force, dryRun } = options
  if (!validName(name)) throw new Error('theme name: use lowercase letters, digits, "-" and "_"')
  const target = path.join(repo, 'themes', name)
  const relative = path.relative(repo, target)
  if (await exists(target) && !force) {
    throw new Error(`${relative} already exists; pass force to overwrite its files`)
  }
  const source = path.join(repo, 'themes', 'retro-mint', 'theme.toml')
  let manifest
  try {
    manifest = await readFile(source, 'utf8')
  } catch {
    throw new Error('themes/retro-mint/theme.toml is missing; scaffold a theme by hand instead')
  }
  const text = String(description ?? '').trim() || name
  const escaped = text.replace(/\\/g, '\\\\').replace(/"/g, '\\"').replace(/\n/g, ' ')
  manifest = manifest.replace(/^description\s*=.*$/m, `description = "${escaped}"`)

  let wallpaper
  try {
    const sourceWallpapers = path.join(repo, 'themes', 'retro', 'wallpapers')
    const images = (await readdir(sourceWallpapers)).filter((file) => /\.(png|jpe?g|webp)$/i.test(file)).sort()
    if (images.length > 0) wallpaper = path.join(sourceWallpapers, images[0])
  } catch { /* no reference wallpaper */ }

  if (!dryRun) {
    await mkdir(path.join(target, 'wallpapers'), { recursive: true })
    await writeFile(path.join(target, 'theme.toml'), manifest)
    if (wallpaper) await copyFile(wallpaper, path.join(target, 'wallpapers', '1-wallpaper.png'))
  }
  const lines = [dryRun ? `Would create built-in theme ${relative}:` : `Created built-in theme ${relative}:`, `  ${relative}/theme.toml`, wallpaper ? `  ${relative}/wallpapers/1-wallpaper.png` : '  (add at least one image to wallpapers/)', 'The palette starts from retro-mint with base = "retro"; edit [colors] to make it yours.', 'Next:']
  if (dryRun) {
    lines.push('  rerun with dry_run false to write these files (their contents follow docs/themes.md)')
    lines.push(`  ${checkerCommand(repo)}`)
  } else {
    lines.push(`  yarch dev theme set ${name}       # try it in a throwaway config`)
    lines.push(`  ${checkerCommand(repo)}`)
    lines.push('  docs/themes.md is the full contract')
  }
  return lines.join('\n')
}

// --------------------------------------------------------------------------- guide

const GUIDE_TOPICS = {
  overview: 'Overview',
  checks: 'Checks',
  plugins: 'Plugins',
  themes: 'Themes',
  build: 'Packages and ISO',
  release: 'Release',
}

async function readGuide(topic) {
  const text = await readFile(GUIDE, 'utf8')
  if (topic === 'all') return truncate(text, 16_000)
  const wanted = GUIDE_TOPICS[topic] ?? GUIDE_TOPICS.overview
  const sections = new Map()
  let current
  for (const line of text.split('\n')) {
    const match = /^## (.+)$/.exec(line)
    if (match) {
      current = match[1].trim()
      sections.set(current, [])
      continue
    }
    if (current) sections.get(current).push(line)
  }
  const body = sections.get(wanted)
  if (!body) return truncate(text, 16_000)
  const header = `# Yarch maintainer: ${wanted}\n`
  const topics = `\nTopics: ${Object.keys(GUIDE_TOPICS).join(', ')}, all\n`
  return truncate(`${header}${body.join('\n').trim()}\n${topics}`)
}

// --------------------------------------------------------------------------- tools

const statusTool = {
  name: 'yarch_status',
  description: 'Inspect the yarch distro checkout: version, branch, git state, recent commits, counts of built-in plugins/themes/migrations/registry entries, available build tooling, and the newest ISO and package artifacts. Read-only; call before planning changes or a release.',
  parameters: {
    type: 'object',
    additionalProperties: false,
    properties: { repo: REPO_PARAM },
  },
  output: TEXT_OUTPUT,
  timeoutMs: 120_000,
  async execute(args) {
    const repo = await resolveRepo(args?.repo)
    const { payload } = await statusResult(repo)
    return { text: payload.text }
  },
}

const checkTool = {
  name: 'yarch_check',
  description: 'Run the yarch checkout checks: Python and bash syntax, built-in plugin and theme manifests, migrations, version file and registry schema; optionally the smoke test, the installer dry-run, or everything. Returns per-check pass/fail with failure excerpts. Read-only and offline unless online is true.',
  parameters: {
    type: 'object',
    additionalProperties: false,
    properties: {
      scope: {
        type: 'string',
        enum: ['quick', 'registry', 'smoke', 'installer', 'all'],
        description: 'quick (default) checks manifests and syntax; registry validates the plugin registry; smoke runs test/smoke.sh; installer runs test/installer-dry-run.sh; all runs every scope.',
      },
      online: {
        type: 'boolean',
        description: 'Registry scope only: fetch each pinned entry to validate it (network, slower).',
      },
      repo: REPO_PARAM,
    },
  },
  output: TEXT_OUTPUT,
  timeoutMs: 1_600_000,
  async execute(args) {
    const scope = args?.scope ?? 'quick'
    if (!['quick', 'registry', 'smoke', 'installer', 'all'].includes(scope)) {
      throw new Error(`unknown scope "${scope}"; use quick, registry, smoke, installer or all`)
    }
    const repo = await resolveRepo(args?.repo)
    const { text } = await checkResult(repo, scope, Boolean(args?.online))
    return { text }
  },
}

const validatePluginTool = {
  name: 'yarch_validate_plugin',
  description: 'Validate one yarch plugin directory before merging or submitting it to the registry: plugin.toml fields, bin entries and permissions, [[waybar]] placement, the module definition in waybar.jsonc, and the anchors that exist in the base bars.',
  parameters: {
    type: 'object',
    additionalProperties: false,
    properties: {
      path: {
        type: 'string',
        description: 'Plugin directory, relative to the checkout or absolute.',
      },
      repo: REPO_PARAM,
    },
    required: ['path'],
  },
  output: TEXT_OUTPUT,
  timeoutMs: 120_000,
  async execute(args) {
    const repo = await resolveRepo(args?.repo)
    if (typeof args?.path !== 'string' || args.path.trim() === '') {
      throw new Error('path is required: a plugin directory, relative to the checkout or absolute')
    }
    const pluginPath = path.isAbsolute(args.path) ? args.path : path.resolve(repo, args.path)
    const report = await runChecker(repo, ['--plugin', pluginPath], 120_000)
    return { text: formatCheckReport(report) }
  },
}

const scaffoldTool = {
  name: 'yarch_scaffold',
  description: 'Create a correctly structured built-in yarch plugin or theme from the repository conventions, with a one-line description and a bar module or palette skeleton. Refuses to write over an existing directory unless force is true; dry_run lists the files without writing anything.',
  parameters: {
    type: 'object',
    additionalProperties: false,
    properties: {
      kind: {
        type: 'string',
        enum: ['plugin', 'theme'],
        description: 'What to create: a built-in plugin under plugins/<name> or a theme under themes/<name>.',
      },
      name: {
        type: 'string',
        description: 'Directory name: lowercase letters, digits, "-" and "_".',
      },
      description: {
        type: 'string',
        description: 'One-line description shown by yarch. Defaults to the name.',
      },
      bar: {
        type: 'string',
        description: 'Plugin only: base bar for the module, "main" (top bar) or "desktop". Defaults to main.',
      },
      slot: {
        type: 'string',
        enum: ['left', 'center', 'right'],
        description: 'Plugin only: bar section for the module. Defaults to right.',
      },
      with_waybar: {
        type: 'boolean',
        description: 'Plugin only: create a bar module, waybar.jsonc and styles. Defaults to true; set false for a command or bindings-only plugin.',
      },
      with_script: {
        type: 'boolean',
        description: 'Plugin only: create an executable script in bin/ and list it in plugin.toml. Defaults to true.',
      },
      force: {
        type: 'boolean',
        description: 'Write into an existing directory, overwriting the scaffold files. Defaults to false.',
      },
      dry_run: {
        type: 'boolean',
        description: 'List the files that would be created without writing anything.',
      },
      repo: REPO_PARAM,
    },
    required: ['kind', 'name'],
  },
  output: TEXT_OUTPUT,
  timeoutMs: 120_000,
  async execute(args) {
    const repo = await resolveRepo(args?.repo)
    if (typeof args?.name !== 'string' || args.name.trim() === '') {
      throw new Error('name is required: a lowercase directory name')
    }
    if (args.kind !== 'plugin' && args.kind !== 'theme') {
      throw new Error(`kind must be "plugin" or "theme", got "${args.kind}"`)
    }
    if (args.kind === 'plugin') {
      return {
        text: await scaffoldPlugin(repo, {
          name: args.name,
          description: args.description,
          bar: args.bar ?? 'main',
          slot: args.slot ?? 'right',
          withBar: args.with_waybar !== false,
          withScript: args.with_script !== false,
          force: args.force === true,
          dryRun: args.dry_run === true,
        }),
      }
    }
    return {
      text: await scaffoldTheme(repo, {
        name: args.name,
        description: args.description,
        force: args.force === true,
        dryRun: args.dry_run === true,
      }),
    }
  },
}

const guideTool = {
  name: 'yarch_guide',
  description: 'Read the yarch maintainer playbook: layering and ownership, the check matrix, how to add a plugin or theme, how packages and the ISO are built, and the release steps.',
  parameters: {
    type: 'object',
    additionalProperties: false,
    properties: {
      topic: {
        type: 'string',
        enum: ['overview', 'checks', 'plugins', 'themes', 'build', 'release', 'all'],
        description: 'Section to read. Defaults to overview.',
      },
    },
  },
  output: TEXT_OUTPUT,
  timeoutMs: 30_000,
  async execute(args) {
    return { text: await readGuide(args?.topic ?? 'overview') }
  },
}

const TOOLS = [statusTool, checkTool, validatePluginTool, scaffoldTool, guideTool]

const API_STATUS = '/api/yarch/status'
const API_CHECK = '/api/yarch/check'
const CHECK_SCOPES = ['quick', 'registry', 'smoke', 'installer', 'all']

function jsonResponse(res, statusCode, value) {
  const body = JSON.stringify(value)
  res.writeHead(statusCode, {
    'content-type': 'application/json; charset=utf-8',
    'cache-control': 'no-store',
    'content-length': Buffer.byteLength(body),
  })
  res.end(body)
}

/** POST only, and only from a page this origin serves: the route is not an open API. */
function sameOriginPost(req) {
  if (req.method !== 'POST') return false
  const site = req.headers['sec-fetch-site']
  if (site !== undefined && site !== 'same-origin') return false
  const origin = req.headers.origin
  const host = req.headers.host
  if (typeof origin !== 'string' || typeof host !== 'string') return false
  try {
    return new URL(origin).host === host
  } catch {
    return false
  }
}

async function readJsonBody(req) {
  let body = ''
  for await (const chunk of req) {
    body += chunk
    if (body.length > 16_384) throw new Error('request body too large')
  }
  return body === '' ? {} : JSON.parse(body)
}

/** The settings dashboard calls these routes; they share the tools' operations. */
function registerDashboardRoutes(ctx, webServer) {
  const route = (path, operation) => {
    ctx.effect(() => webServer.register({
      kind: 'exact',
      path,
      async handler(req, res) {
        if (!sameOriginPost(req)) {
          jsonResponse(res, 403, { ok: false, error: 'refused: post this route from the yarch web page' })
          return
        }
        try {
          const body = await readJsonBody(req)
          jsonResponse(res, 200, { ok: true, ...(await operation(body)) })
        } catch (error) {
          jsonResponse(res, 500, { ok: false, error: error instanceof Error ? error.message : String(error) })
        }
      },
    }), `yarch-maintainer: ${path}`)
  }
  route(API_STATUS, async () => {
    const repo = await resolveRepo()
    const { payload } = await statusResult(repo)
    return { status: payload }
  })
  route(API_CHECK, async (body) => {
    const scope = body?.scope ?? 'quick'
    if (!CHECK_SCOPES.includes(scope)) throw new Error(`unknown scope "${scope}"; use ${CHECK_SCOPES.join(', ')}`)
    const repo = await resolveRepo()
    const { report } = await checkResult(repo, scope, false)
    return { report }
  })
}

export function apply(ctx) {
  for (const tool of TOOLS) {
    ctx.effect(() => ctx.tools.register(tool))
  }
  // webServer may compose after this plugin: register the dashboard routes when it appears
  // instead of reading it once in apply, which would leave them missing after a restart.
  ctx.inject(['webServer'], (webCtx) => {
    registerDashboardRoutes(ctx, webCtx.webServer)
  })
}
