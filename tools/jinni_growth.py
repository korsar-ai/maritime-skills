#!/usr/bin/env python3
from __future__ import annotations

import html
import json
import math
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPO_SLUG = os.environ.get('MARITIME_SKILLS_REPO', 'korsar-ai/maritime-skills')
UMAMI_SITE_ID = os.environ.get('KORSAR_UMAMI_SITE_ID', '409f59aa-e0ab-48f4-a8b7-40dba3142a38')
UMAMI_BASE = os.environ.get('KORSAR_UMAMI_BASE', 'https://korsar.ai/analytics').rstrip('/')
HF_AUTHOR = os.environ.get('KORSAR_HF_AUTHOR', 'KorsarAi')


def log_score(value: float, target: float, max_pts: float) -> float:
    if value <= 0 or target <= 0 or max_pts <= 0:
        return 0.0
    return round(max_pts * min(1.0, math.log1p(float(value)) / math.log1p(float(target))), 2)


def run_tests() -> tuple[bool, int, str]:
    proc = subprocess.run(
        [sys.executable, '-m', 'unittest', 'discover', '-s', str(ROOT / 'tests'), '-v'],
        capture_output=True,
        text=True,
        cwd=str(ROOT),
        check=False,
    )
    out = (proc.stdout + '\n' + proc.stderr).strip()
    ran = 0
    for line in out.splitlines():
        if line.startswith('Ran ') and ' test' in line:
            try:
                ran = int(line.split()[1])
            except ValueError:
                pass
    return proc.returncode == 0, ran, out


def audit_skills() -> list[dict[str, Any]]:
    rows = []
    for sdir in sorted((ROOT / 'skills').iterdir()):
        if not sdir.is_dir():
            continue
        md = sdir / 'SKILL.md'
        scripts = sorted((sdir / 'scripts').glob('*.py'))
        ok = False
        desc = ''
        if md.is_file():
            txt = md.read_text(encoding='utf-8')
            ok = txt.startswith('---\n') and f'name: {sdir.name}' in txt and 'description:' in txt and len(scripts) >= 1
            for line in txt.splitlines():
                if line.startswith('description:'):
                    desc = line.split(':', 1)[1].strip()
                    break
        rows.append({'name': sdir.name, 'valid': ok, 'scripts': [s.name for s in scripts], 'description': desc})
    return rows


def check_url(url: str, timeout: int = 10) -> tuple[bool, int]:
    req = urllib.request.Request(url, headers={'User-Agent': 'korsar-maritime-skills-audit/2.0'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 400, resp.status
    except urllib.error.HTTPError as e:
        return False, e.code
    except Exception:
        return False, 0


def fetch_github_stats(slug: str) -> dict[str, Any]:
    headers = {'User-Agent': 'korsar-maritime-skills-audit/2.0', 'Accept': 'application/vnd.github+json'}
    token = os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN')
    if token:
        headers['Authorization'] = f'Bearer {token}'
    stats: dict[str, Any] = {'repo': slug, 'stars': 0, 'forks': 0, 'watchers': 0, 'open_issues': 0, 'clones_14d': 0, 'views_14d': 0, 'reachable': False}
    try:
        req = urllib.request.Request(f'https://api.github.com/repos/{slug}', headers=headers)
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            stats.update({
                'stars': int(data.get('stargazers_count', 0)),
                'forks': int(data.get('forks_count', 0)),
                'watchers': int(data.get('subscribers_count', 0)),
                'open_issues': int(data.get('open_issues_count', 0)),
                'reachable': True,
            })
    except Exception:
        return stats
    if token:
        for key, ep in (('clones_14d', 'traffic/clones'), ('views_14d', 'traffic/views')):
            try:
                req = urllib.request.Request(f'https://api.github.com/repos/{slug}/{ep}', headers=headers)
                with urllib.request.urlopen(req, timeout=10) as resp:
                    stats[key] = int(json.loads(resp.read().decode('utf-8')).get('count', 0))
            except Exception:
                pass
    return stats


def fetch_site_and_hf() -> dict[str, int]:
    out = {'korsar_pv_7d': 0, 'korsar_uv_7d': 0, 'hf_downloads': 0, 'hf_likes': 0}
    tok = (os.environ.get('KORSAR_UMAMI_TOKEN') or '').strip()
    if tok:
        now_ms = int(time.time() * 1000)
        week_ms = now_ms - 7 * 86400 * 1000
        url = f'{UMAMI_BASE}/api/websites/{UMAMI_SITE_ID}/stats?startAt={week_ms}&endAt={now_ms}'
        try:
            req = urllib.request.Request(url, headers={'Authorization': f'Bearer {tok}', 'User-Agent': 'korsar-maritime-skills-audit/2.0'})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode('utf-8'))
                out['korsar_pv_7d'] = int(data.get('pageviews', 0))
                out['korsar_uv_7d'] = int(data.get('visitors', 0))
        except Exception:
            pass
    try:
        req = urllib.request.Request(f'https://huggingface.co/api/datasets?author={HF_AUTHOR}', headers={'User-Agent': 'korsar-maritime-skills-audit/2.0'})
        with urllib.request.urlopen(req, timeout=10) as resp:
            ds = json.loads(resp.read().decode('utf-8'))
            if isinstance(ds, list):
                out['hf_downloads'] = sum(int(d.get('downloads') or 0) for d in ds)
                out['hf_likes'] = sum(int(d.get('likes') or 0) for d in ds)
    except Exception:
        pass
    return out


def compute_growth_score(tests_ok: bool, tests_ran: int, valid_skills: int, links: dict[str, tuple[bool, int]], docs_ok: bool, gh: dict[str, Any], eco: dict[str, int]) -> tuple[float, dict[str, float], list[str]]:
    test_pts = 10.0 if tests_ok and tests_ran > 0 else 0.0
    skill_pts = min(15.0, valid_skills * 1.5)
    link_pts = 5.0 * (sum(1 for ok, _ in links.values() if ok) / max(len(links), 1))
    doc_pts = 5.0 if docs_ok else 0.0
    quality_pts = round(test_pts + skill_pts + link_pts + doc_pts, 2)

    stars_pts = log_score(gh.get('stars', 0), 100, 25.0)
    forks_pts = log_score(gh.get('forks', 0) + gh.get('watchers', 0), 30, 10.0)
    traffic_pts = log_score((gh.get('views_14d') or 0) + 2 * (gh.get('clones_14d') or 0), 300, 10.0)
    github_pts = round(stars_pts + forks_pts + traffic_pts, 2)

    site_pts = log_score(eco.get('korsar_uv_7d', 0), 250, 10.0)
    hf_pts = log_score(eco.get('hf_downloads', 0) + 20 * eco.get('hf_likes', 0), 5000, 10.0)
    ecosystem_pts = round(site_pts + hf_pts, 2)

    score = round(quality_pts + github_pts + ecosystem_pts, 2)
    breakdown = {'quality_pts': quality_pts, 'github_pts': github_pts, 'ecosystem_pts': ecosystem_pts}

    gaps: list[str] = []
    if valid_skills < 10:
        gaps.append(f'catalog gap: {valid_skills} verified skills (target >= 10 high-utility maritime agent skills)')
    for u, (ok, code) in links.items():
        if not ok:
            gaps.append(f'link gap: {u} returned HTTP {code}')
    if gh.get('stars', 0) < 100:
        gaps.append(
            f'github stars gap: stars={gh.get("stars", 0)} (target 100), forks={gh.get("forks", 0)} '
            '— improve README developer hook, copy-paste Claude/MCP quickstart, runnable demos, GitHub topics/badges, and cross-links to korsar.ai & KorsarAi/maritime-sim-samples'
        )
    if (gh.get('views_14d') or 0) + (gh.get('clones_14d') or 0) < 100:
        gaps.append(
            f'repo traffic gap: views_14d={gh.get("views_14d", 0)}, clones_14d={gh.get("clones_14d", 0)} '
            '— add high-demand maritime skills (COLREG, AIS, NMEA 2000, weather routing, harbor docking) with clear search keywords and examples'
        )
    return score, breakdown, gaps


def sync_bearing(score: float, gh: dict[str, Any], valid_skills: int) -> str:
    base = (os.environ.get('BEARING_URL') or '').rstrip('/')
    token = os.environ.get('BEARING_TOKEN') or ''
    if not base or not token:
        return 'skipped (BEARING_URL/BEARING_TOKEN not set)'
    payload = json.dumps({
        'source': 'maritime-skills-growth',
        'score': score,
        'stars': gh.get('stars', 0),
        'forks': gh.get('forks', 0),
        'valid_skills': valid_skills,
        'recorded_at': datetime.now(timezone.utc).isoformat(),
    }).encode('utf-8')
    req = urllib.request.Request(
        f'{base}/api/metrics',
        data=payload,
        headers={'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'},
        method='POST',
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return f'synced ({resp.status})'
    except Exception as e:
        return f'error ({e})'


def render_artifact(path: Path, report: dict[str, Any]) -> None:
    rows = ''.join(
        f'<tr><td><code>{html.escape(s["name"])}</code></td>'
        f'<td>{"PASS" if s["valid"] else "FAIL"}</td>'
        f'<td><code>{html.escape(", ".join(s["scripts"]))}</code></td>'
        f'<td>{html.escape(s["description"])}</td></tr>'
        for s in report['skills']
    )
    links = ''.join(
        f'<li><a href="{html.escape(u)}">{html.escape(u)}</a> — HTTP {code} ({"OK" if ok else "DOWN"})</li>'
        for u, (ok, code) in report['links'].items()
    )
    gap_items = ''.join(f'<li>{html.escape(g)}</li>' for g in report['gaps']) or '<li>All targets met.</li>'
    gh = report['github']
    eco = report['ecosystem']
    bd = report['breakdown']
    doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>maritime-skills Growth &amp; Traction Report</title>
<style>
body{{font-family:system-ui,-apple-system,sans-serif;background:#0b1220;color:#e2e8f0;margin:2rem auto;max-width:960px;line-height:1.5}}
h1,h2{{color:#f8fafc}} .grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:1rem;margin:1.25rem 0}}
.card{{background:#131e33;border:1px solid #243554;border-radius:10px;padding:1rem}}
.val{{font-size:1.75rem;font-weight:700;color:#38bdf8}} .lbl{{font-size:.8rem;color:#94a3b8;text-transform:uppercase}}
table{{width:100%;border-collapse:collapse;background:#131e33;border-radius:10px;overflow:hidden}}
th,td{{padding:.65rem .8rem;border-bottom:1px solid #243554;text-align:left;font-size:.9rem}}
th{{color:#94a3b8;font-weight:600}} a{{color:#38bdf8}} code{{color:#bae6fd}}
</style></head><body>
<h1>korsar-ai/maritime-skills — Daily Growth &amp; Adoption</h1>
<p>Generated {html.escape(report['generated_utc'])} · Quality {bd['quality_pts']:.1f}/35 · GitHub {bd['github_pts']:.1f}/45 · Site+HF {bd['ecosystem_pts']:.1f}/20</p>
<div class="grid">
  <div class="card"><div class="lbl">Growth Score</div><div class="val">{report['score']:.2f}</div></div>
  <div class="card"><div class="lbl">GitHub Stars</div><div class="val">{gh['stars']}</div></div>
  <div class="card"><div class="lbl">GitHub Forks</div><div class="val">{gh['forks']}</div></div>
  <div class="card"><div class="lbl">korsar.ai 7d UV</div><div class="val">{eco['korsar_uv_7d']}</div></div>
  <div class="card"><div class="lbl">HF Downloads</div><div class="val">{eco['hf_downloads']}</div></div>
  <div class="card"><div class="lbl">Verified Skills</div><div class="val">{report['valid_skills']} / {len(report['skills'])}</div></div>
</div>
<h2>Prioritized Growth Actions</h2><ul>{gap_items}</ul>
<h2>Skills Catalog ({report['tests_ran']} unit tests: {"PASS" if report['tests_ok'] else "FAIL"})</h2>
<table><thead><tr><th>Skill</th><th>Status</th><th>CLI</th><th>Description</th></tr></thead><tbody>{rows}</tbody></table>
<h2>Ecosystem Links</h2><ul>{links}</ul>
</body></html>"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(doc, encoding='utf-8')


def main() -> None:
    tests_ok, tests_ran, test_out = run_tests()
    skills = audit_skills()
    valid_skills = sum(1 for s in skills if s['valid'])
    links = {
        'https://korsar.ai': check_url('https://korsar.ai'),
        'https://map.korsar.ai': check_url('https://map.korsar.ai'),
        'https://korsar.ai/sentinel': check_url('https://korsar.ai/sentinel'),
    }
    gh = fetch_github_stats(REPO_SLUG)
    eco = fetch_site_and_hf()
    docs_ok = (ROOT / 'README.md').is_file() and (ROOT / 'SPEC.md').is_file() and (ROOT / 'LICENSE').is_file()
    score, breakdown, gaps = compute_growth_score(tests_ok, tests_ran, valid_skills, links, docs_ok, gh, eco)

    bearing_status = sync_bearing(score, gh, valid_skills)
    report = {
        'generated_utc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'score': score,
        'breakdown': breakdown,
        'gaps': gaps,
        'tests_ok': tests_ok,
        'tests_ran': tests_ran,
        'valid_skills': valid_skills,
        'skills': skills,
        'links': links,
        'github': gh,
        'ecosystem': eco,
        'bearing_sync': bearing_status,
    }

    art_env = os.environ.get('JINNI_ARTIFACT')
    if art_env:
        art_path = Path(art_env)
    elif Path('/work').is_dir():
        art_path = Path('/work/artifact.html')
    else:
        art_path = ROOT / '.artifact.html'
    render_artifact(art_path, report)

    print(
        f'maritime_skills_score={score:.2f}/100 | quality={breakdown["quality_pts"]:.1f}/35 '
        f'| gh_stars={gh["stars"]} gh_forks={gh["forks"]} views_14d={gh["views_14d"]} '
        f'| korsar_uv_7d={eco["korsar_uv_7d"]} hf_dl={eco["hf_downloads"]} | gaps={len(gaps)}'
    )
    for g in gaps:
        print(f'  - {g}')
    metrics = {
        'maritime_skills_score': score,
        'quality_pts': breakdown['quality_pts'],
        'github_pts': breakdown['github_pts'],
        'ecosystem_pts': breakdown['ecosystem_pts'],
        'gh_stars': gh['stars'],
        'gh_forks': gh['forks'],
        'gh_views_14d': gh['views_14d'],
        'gh_clones_14d': gh['clones_14d'],
        'korsar_pv_7d': eco['korsar_pv_7d'],
        'korsar_uv_7d': eco['korsar_uv_7d'],
        'hf_downloads': eco['hf_downloads'],
        'hf_likes': eco['hf_likes'],
        'valid_skills': valid_skills,
        'gaps': len(gaps),
    }
    print(f'__JINNI_METRICS__:{json.dumps(metrics)}')
    if not tests_ok:
        print(test_out, file=sys.stderr)
        sys.exit(1)
    print(f'{score:.2f}')


if __name__ == '__main__':
    main()
