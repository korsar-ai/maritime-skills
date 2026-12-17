#!/usr/bin/env python3
from __future__ import annotations

import html
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPO_SLUG = os.environ.get('MARITIME_SKILLS_REPO', 'korsar-ai/maritime-skills')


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
    req = urllib.request.Request(url, headers={'User-Agent': 'korsar-maritime-skills-audit/1.0'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 400, resp.status
    except urllib.error.HTTPError as e:
        return False, e.code
    except Exception:
        return False, 0


def fetch_github_stats(slug: str) -> dict[str, Any]:
    headers = {'User-Agent': 'korsar-maritime-skills-audit/1.0', 'Accept': 'application/vnd.github+json'}
    token = os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN')
    if token:
        headers['Authorization'] = f'Bearer {token}'
    stats: dict[str, Any] = {'repo': slug, 'stars': 0, 'forks': 0, 'watchers': 0, 'open_issues': 0, 'clones_14d': None, 'views_14d': None, 'reachable': False}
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
    gh = report['github']
    doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>maritime-skills Growth &amp; Quality Report</title>
<style>
body{{font-family:system-ui,-apple-system,sans-serif;background:#0b1220;color:#e2e8f0;margin:2rem auto;max-width:960px;line-height:1.5}}
h1,h2{{color:#f8fafc}} .grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:1rem;margin:1.25rem 0}}
.card{{background:#131e33;border:1px solid #243554;border-radius:10px;padding:1rem}}
.val{{font-size:1.75rem;font-weight:700;color:#38bdf8}} .lbl{{font-size:.8rem;color:#94a3b8;text-transform:uppercase}}
table{{width:100%;border-collapse:collapse;background:#131e33;border-radius:10px;overflow:hidden}}
th,td{{padding:.65rem .8rem;border-bottom:1px solid #243554;text-align:left;font-size:.9rem}}
th{{color:#94a3b8;font-weight:600}} a{{color:#38bdf8}} code{{color:#bae6fd}}
</style></head><body>
<h1>korsar-ai/maritime-skills — Daily Growth &amp; Verification</h1>
<p>Generated {html.escape(report['generated_utc'])} · Bearing sync: {html.escape(report['bearing_sync'])}</p>
<div class="grid">
  <div class="card"><div class="lbl">Composite Score</div><div class="val">{report['score']:.2f}</div></div>
  <div class="card"><div class="lbl">GitHub Stars</div><div class="val">{gh['stars']}</div></div>
  <div class="card"><div class="lbl">GitHub Forks</div><div class="val">{gh['forks']}</div></div>
  <div class="card"><div class="lbl">Verified Skills</div><div class="val">{report['valid_skills']} / {len(report['skills'])}</div></div>
</div>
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
        'https://map.korsar.ai': check_url('https://map.korsar.ai'),
        'https://korsar.ai/sentinel': check_url('https://korsar.ai/sentinel'),
    }
    gh = fetch_github_stats(REPO_SLUG)

    docs_ok = (ROOT / 'README.md').is_file() and (ROOT / 'SPEC.md').is_file() and (ROOT / 'LICENSE').is_file()
    test_pts = 40.0 if tests_ok and tests_ran > 0 else 0.0
    skill_pts = min(30.0, valid_skills * 3.0)
    link_pts = 15.0 * (sum(1 for ok, _ in links.values() if ok) / max(len(links), 1))
    doc_pts = 15.0 if docs_ok else 0.0
    adoption_pts = gh['stars'] * 5.0 + gh['forks'] * 10.0
    score = round(test_pts + skill_pts + link_pts + doc_pts + adoption_pts, 2)

    bearing_status = sync_bearing(score, gh, valid_skills)
    report = {
        'generated_utc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'score': score,
        'tests_ok': tests_ok,
        'tests_ran': tests_ran,
        'valid_skills': valid_skills,
        'skills': skills,
        'links': links,
        'github': gh,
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

    print(f'tests_ok={tests_ok} tests_ran={tests_ran} valid_skills={valid_skills} stars={gh["stars"]} forks={gh["forks"]} artifact={art_path}')
    if not tests_ok:
        print(test_out, file=sys.stderr)
        sys.exit(1)
    print(f'{score:.2f}')


if __name__ == '__main__':
    main()
