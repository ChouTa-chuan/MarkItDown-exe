"""唯讀核對再散布證據與同一候選 X 的綁定，不改 gates 旗標或登記狀態。"""
import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = 'packaging/redistribution/obligations.json'
PIN = 'packaging/ocr-models/ppocrv6-small-rec.json'
ATTACHMENTS = ('MODEL-NOTICE.md', 'PaddleOCR-LICENSE.txt')
CATALOG_ROOTS = ('packaging/embedded', 'packaging/qt/6.12.0/thirdparty', 'packaging/microsoft')
RULES = frozenset(('candidate-review', 'bundled', 'row-hashes', 'native-sha', 'x-tree-blob',
                   'decision-archive', 'catalog-source', 'review-derived'))
MANIFEST_FIELDS = frozenset(('schema_version', 'source_commit', 'reviews', 'rows'))
ROW_FIELDS = frozenset(('profile', 'owner', 'location', 'path', 'sha256', 'rule'))
RULE_FIELDS = {'bundled': frozenset(('bundle_path',)), 'x-tree-blob': frozenset(('git_blob',))}
PASS, FAIL, SKIP = '通過', '失敗', '未執行'
INCOMPLETE = 3
DECISION = re.compile(r'docs/history/status/\d{4}-\d{2}-\d{2}-[a-z0-9][a-z0-9-]*\.md')
HISTORY_DIR = re.compile(r'[^/]+-fixed-review(?:-[^/]+)?')
DISCLOSURES = frozenset(('known-gaps.json', 'known-gaps.md', 'test-build-limitations.md', *ATTACHMENTS))
BAD_INPUT = '稽核輸入結構錯誤'
BAD_REF = '證據路徑或檔案摘要不符'
BAD_REVIEW = '來源審閱未明確固定到指定候選'
BAD_ROWS = '來源列與候選逐檔摘要或集合不符'
BAD_NATIVE = '觀測的原生檔案或摘要與候選不符'
BAD_BUNDLE = '證據未列入候選實物或摘要不符'
BAD_GIT = '候選 Git 物件不存在或摘要不符'
BAD_ARCHIVE = '決定證據不是固定決定存檔'
BAD_CATALOG = '目錄來源或來源審閱引用與候選不符'
BAD_OLD = '舊候選審閱證據未經逐列或原生檔案重綁'
BAD_RULE = '規則未知或不適用於此類證據'
BAD_MISSING = '證據沒有綁定列'
BAD_EXTRA = '綁定列沒有證據引用'
BAD_DUPLICATE = '證據或綁定列重複'
BAD_DERIVED_SOURCE = '衍生證據的來源提交或審閱指紋不符'
BAD_DERIVED_HASH = '衍生證據的檔案摘要與候選清單不符'


class AuditError(ValueError):
    """錯誤訊息固定，不回傳原始例外、系統路徑或環境內容。"""


def require(condition, message=BAD_INPUT):
    if not condition:
        raise AuditError(message)


def is_hex(value, size):
    return isinstance(value, str) and re.fullmatch(f'[0-9a-f]{{{size}}}', value) is not None


def relpath(value):
    require(isinstance(value, str) and value and not re.search(r'[\\:\x00-\x1f\x7f]', value)
            and all(part not in ('', '.', '..') for part in value.split('/')), BAD_REF)
    return value


def stable_path(root, name):
    path = root / relpath(name)
    require(not path.is_symlink()
            and not any((root / p).is_symlink() for p in path.relative_to(root).parents)
            and path.is_file(), BAD_REF)
    return path


def hash_file(path):
    try:
        with path.open('rb') as stream:
            return hashlib.file_digest(stream, 'sha256').hexdigest()
    except OSError:
        raise AuditError(BAD_REF) from None


def worktree_blob_id(path):
    # Git blob 的 SHA-1 包含 Git header；內容 SHA-256 已由證據外層檢查。
    # 這只核對工作樹位元組與宣告，不能取代 --git 查證路徑位於 X。
    digest = hashlib.sha1(usedforsecurity=False)
    digest.update(f'blob {path.stat().st_size}\0'.encode('ascii'))
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def safe_json(path):
    def unique(pairs):
        result = dict(pairs)
        require(len(result) == len(pairs))
        return result

    def invalid(_value):
        raise AuditError(BAD_INPUT)

    try:
        require(path.stat().st_size <= 8 * 1024 * 1024)
        return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique, parse_constant=invalid)
    except (OSError, UnicodeError, ValueError, RecursionError):
        raise AuditError(BAD_INPUT) from None


def pointer(value):
    return value.replace('~', '~0').replace('/', '~1')


@dataclass(frozen=True)
class Evidence:
    profile: str
    owner: str
    location: str
    path: str
    sha256: str
    blocking: bool

    @property
    def key(self):
        return self.profile, self.owner, self.location


def read_ref(root, ref):
    require(isinstance(ref, dict), BAD_REF)
    path = relpath(ref.get('path'))
    sha = ref.get('sha256')
    require(is_hex(sha, 64) and hash_file(stable_path(root, path)) == sha, BAD_REF)
    return path


def catalog_refs(data, name, loc=''):
    """展開每個有指紋的儲存庫引用。Qt 的文字別名沿用 evidence_files 的指紋；
    Windows 上游絕對路徑是探測結果，不是可在此 repo 開啟的證據檔。
    """
    if isinstance(data, dict):
        ref = data.get('path')
        if 'sha256' in data and 'path' in data and not loc.startswith('/references/'):
            if name.startswith(CATALOG_ROOTS[1] + '/') and loc.startswith('/evidence_files/'):
                ref = str(Path(name).parent.as_posix()) + '/' + relpath(ref)
            yield loc, ref, data['sha256']
        for k, v in data.items():
            yield from catalog_refs(v, name, f'{loc}/{pointer(k)}')
    elif isinstance(data, list):
        for i, v in enumerate(data):
            yield from catalog_refs(v, name, f'{loc}/{i}')


def enumerate_evidence(root):
    registry = safe_json(stable_path(root, REGISTRY))
    require(type(registry.get('schema_version')) is int and registry['schema_version'] == 3
            and set(registry['profiles']) == {'base', 'cpu'})
    evidence, owners, open_entries = [], {}, []
    for profile, config in registry['profiles'].items():
        ids = set()
        for entry in config['entries']:
            ident, status = entry['id'], entry['status']
            require(isinstance(ident, str) and re.fullmatch('[a-z0-9-]+', ident)
                    and ident not in ids and status in ('open', 'user_approved', 'evidence_complete'))
            ids.add(ident)
            blocking = status != 'open'
            refs = entry['evidence']
            require(isinstance(refs, list) and (refs or not blocking))
            require(len({ref['path'] for ref in refs}) == len(refs), BAD_DUPLICATE)
            refs_with_locations = [(f'/evidence/{i}', ref) for i, ref in enumerate(refs)]
            if entry.get('decision_source') is not None:
                refs_with_locations.append(('/decision_source', entry['decision_source']))
            if not blocking:
                open_entries.append((profile, ident))
            for loc, ref in refs_with_locations:
                evidence.append(Evidence(profile, ident, loc, relpath(ref['path']), ref['sha256'], blocking))
    for prefix in CATALOG_ROOTS:
        directory = root / prefix
        if not directory.exists():
            continue
        require(not directory.is_symlink(), BAD_REF)
        for f in sorted(directory.glob('*.json')):
            name = f.relative_to(root).as_posix()
            d = safe_json(stable_path(root, name))
            profile = d.get('profile', 'base' if prefix == CATALOG_ROOTS[1] else None)
            require(profile in ('base', 'cpu'))
            owners[name] = d
            evidence.append(Evidence(profile, name, '/@catalog', name, hash_file(f), True))
            refs = list(catalog_refs(d, name))
            if prefix == CATALOG_ROOTS[1]:
                known = {r['path']: r['sha256'] for r in d.get('evidence_files', [])}
                require(len(known) == len(d.get('evidence_files', [])), BAD_DUPLICATE)
                for i, component in enumerate(d.get('components', [])):
                    aliases = [('attribution/path', component['attribution']['path'])]
                    aliases.extend((f'original_notices/{j}', p)
                                   for j, p in enumerate(component['original_notices']))
                    for label, path in aliases:
                        require(path in known, BAD_REF)
                        refs.append((f'/components/{i}/{label}', prefix + '/' + relpath(path), known[path]))
            for loc, path, sha in refs:
                evidence.append(Evidence(profile, name, loc, relpath(path), sha, True))
    # pin 與附件是受管 CPU 的固定證據。舊候選若沒有這些 bytes，結果保留缺口而非宣稱已重綁。
    if (root / PIN).exists():
        pin = safe_json(stable_path(root, PIN))
        evidence.append(Evidence('cpu', PIN, '/pin', PIN, hash_file(root / PIN), True))
        for filename, slot in zip(ATTACHMENTS, ('note', 'license'), strict=True):
            require(pin[slot]['file'] == filename)
            evidence.append(Evidence('cpu', PIN, f'/{slot}', f'packaging/ocr-models/{filename}',
                                     pin[slot]['sha256'], True))
    return evidence, owners, open_entries, registry


def map_hashes(rows, path_key, sha_key, error):
    require(isinstance(rows, list), error)
    result = {}
    for row in rows:
        try:
            path = relpath(row[path_key])
            digest = row[sha_key]
        except (KeyError, TypeError, AuditError):
            raise AuditError(error) from None
        require(is_hex(digest, 64) and path.casefold() not in result, error)
        result[path.casefold()] = (path, digest)
    return result


@dataclass(frozen=True)
class Review:
    path: str
    sha256: str
    inventory: dict
    origin: dict
    native: dict


def review_from(root, ref, x, profile):
    path = read_ref(root, ref)
    d = safe_json(stable_path(root, path))
    raw = d['classification_input']['report']
    selection = d['selection']
    require(d['check'] == 'candidate-source-review' and type(d['schema_version']) is int and d['schema_version'] == 1
            and d['accepted'] is True and selection['explicitly_pinned'] is True
            and selection['event'] == 'workflow_dispatch' and selection['source_commit'] == x
            and d['profile'] == raw['profile'] == profile and raw['source_commit'] == x, BAD_REVIEW)
    inventory = map_hashes(raw['candidate_inventory']['files'], 'path', 'sha256', BAD_REVIEW)
    origin = map_hashes([r for r in d['classification']['files'] if r['status'] == 'origin-known'],
                        'path', 'sha256', BAD_REVIEW)
    native = map_hashes(raw['native_files'], 'file', 'bundled_sha256', BAD_REVIEW)
    require(inventory and all(inventory.get(k) == v for k, v in origin.items()), BAD_REVIEW)
    return Review(path, ref['sha256'], inventory, origin, native)


def observed_hashes(data):
    """讀真正觀測欄位，而不是讓綁定列自行聲稱被量測的 path/hash。"""
    check = data.get('check')
    pairs = []
    if check == 'cryptography-openssl':
        row = data['observed']
        # 新觀測以相對 site-packages 的完整路徑為鍵（與候選清單相同）。舊觀測只有檔名，
        # 維持原本的檔名鍵，因此仍無法對上候選列；這是既有證據的限制，不以放寬規則處理。
        key = row.get('binary_path', row['binary'])
        require(isinstance(key, str) and key.rsplit('/', 1)[-1] == row['binary'], BAD_NATIVE)
        pairs.append((key, row['binary_sha256']))
    elif check in ('microsoft-runtime-evidence', 'microsoft-runtime-probe'):
        pairs.extend((row['file'], row['sha256']) for row in data['files'])
    elif check in ('embedded-runtime-observation', 'embedded-runtime-versions', 'cpu-native-observation'):
        records = data['records']
        if isinstance(records, dict):
            records = records.values()
        for row in records:
            if row.get('status') not in (None, 'observed'):
                continue
            pairs.extend(row.get('binaries', {}).items())
            if row.get('binary'):
                pairs.append((row['binary']['file'], row['binary']['sha256']))
        if check == 'cpu-native-observation':
            pairs.extend((path, info['sha256']) for path, info in data.get('microsoft', {}).items())
            if 'delayed_windows' in data:
                # B3-9d 的實際載入檔案是額外證據，不可只驗舊 records 中的子集。
                loaded = data['delayed_windows'].get('loaded_modules')
                require(isinstance(loaded, dict) and loaded, BAD_NATIVE)
                pairs.extend(loaded.items())
    else:
        raise AuditError(BAD_NATIVE)
    require(pairs, BAD_NATIVE)
    result = {}
    for path, digest in pairs:
        key = relpath(path).casefold()
        require(is_hex(digest, 64) and result.get(key, digest) == digest, BAD_NATIVE)
        result[key] = digest
    return result


def git_blob(root, x, path, expected, sha):
    """只讀 X 的本地物件，partial clone 不准隱式補抓網路物件。"""
    git = shutil.which('git')
    require(git is not None, BAD_GIT)
    env = {'PATH': os.defpath, 'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': os.devnull,
           'GIT_NO_LAZY_FETCH': '1', 'GIT_NO_REPLACE_OBJECTS': '1', 'GIT_ALLOW_PROTOCOL': ''}
    # 舊版 Git 可能忽略 GIT_NO_LAZY_FETCH。空白協定清單仍會禁止隱式抓取。
    # Windows 啟動子行程時仍需 SystemRoot，保留此項即可避免帶入其他環境設定。
    if os.name == 'nt':
        env['SystemRoot'] = os.environ.get('SystemRoot', r'C:\Windows')

    def run(*args):
        try:
            return subprocess.run([git, '--no-replace-objects', '-C', str(root), *args],
                                  env=env, check=True, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, timeout=10).stdout
        except (OSError, subprocess.SubprocessError):
            raise AuditError(BAD_GIT) from None
    obj = run('rev-parse', '--verify', f'{x}:{path}').strip()
    require(obj == expected.encode() and run('cat-file', '-t', expected).strip() == b'blob'
            and hashlib.sha256(run('cat-file', 'blob', expected)).hexdigest() == sha, BAD_GIT)


def check_review_derived(data, x, review):
    """以同一 profile 的 X 審閱驗證後續產出的證據，允許只引用實物清單的一部分。"""
    require(isinstance(data, dict), BAD_DERIVED_SOURCE)
    fixed = data.get('fixed_candidate', {})
    require(isinstance(fixed, dict), BAD_DERIVED_SOURCE)
    sources = [section['source_commit'] for section in (data, fixed) if 'source_commit' in section]
    refs = [section[key] for section, key in ((data, 'source_review'), (fixed, 'review')) if key in section]
    expected = dict(path=review.path, sha256=review.sha256)
    # 兩種證據格式可共存，出現互相矛盾的提交或審閱引用時不能擇一放行。
    require(sources and all(source == x for source in sources) and refs and all(ref == expected for ref in refs),
            BAD_DERIVED_SOURCE)
    pending = [data]
    while pending:
        node = pending.pop()
        if isinstance(node, dict):
            if 'sha256' in node:
                for field in ('path', 'candidate_path'):
                    path = node.get(field)
                    candidate = review.inventory.get(path.casefold()) if isinstance(path, str) else None
                    # 庫內腳本等非實物引用不屬於此規則的證明範圍。
                    require(candidate is None or node['sha256'] == candidate[1], BAD_DERIVED_HASH)
            pending.extend(node.values())
        elif isinstance(node, list):
            pending.extend(node)


def apply_rule(e, row, root, x, review, catalogs, *, git):
    kind = row.get('rule')
    path = e.path
    require(isinstance(kind, str) and kind in RULES, BAD_RULE)
    require(set(row) == ROW_FIELDS | RULE_FIELDS.get(kind, frozenset()), BAD_RULE)
    require(row['path'] == path and row['sha256'] == e.sha256, BAD_REF)
    read_ref(root, dict(path=path, sha256=e.sha256))
    name = Path(path).name
    if name.casefold() == 'evidence-assessment.json':
        require(kind == 'review-derived', BAD_RULE)
    old = any(HISTORY_DIR.fullmatch(p.casefold()) for p in path.split('/'))
    current = review and Path(path).parent == Path(review.path).parent
    require(not old or current or kind in ('row-hashes', 'native-sha', 'review-derived'), BAD_OLD)
    require(review is not None, BAD_REVIEW)
    if name in DISCLOSURES:
        require(kind == 'bundled', BAD_RULE)
    if path == PIN:
        require(kind == 'x-tree-blob', BAD_RULE)
    if e.location == '/decision_source' or DECISION.fullmatch(path):
        require(kind == 'decision-archive', BAD_RULE)
    if name == 'origin-known-review.json':
        require(kind == 'row-hashes', BAD_RULE)
    if ('observation' in name or 'runtime-decoded' in name or 'microsoft-probe' in name) and name.endswith('.json'):
        require(kind == 'native-sha', BAD_RULE)
    if path in catalogs:
        require(kind == 'catalog-source', BAD_RULE)
    if e.location in ('/source_review', '/basis') or name.endswith('-source-review.json'):
        require(kind in ('candidate-review', 'row-hashes', 'native-sha'), BAD_RULE)
    if kind == 'candidate-review':
        # 候選審閱引用必須指向本次選定的報告與整檔指紋。
        require((path, e.sha256) == (review.path, review.sha256), BAD_REVIEW)
    elif kind == 'bundled':
        target = relpath(row['bundle_path'])
        # 揭露檔必須落到對應 profile 的固定路徑，不得改用同名或恰巧同摘要的別份資料。
        if name in DISCLOSURES:
            if name in ATTACHMENTS:
                require(e.profile == 'cpu' and target == '_internal/worker-assets/models/' + name, BAD_BUNDLE)
            else:
                prefix = {'base': '_internal/desktop_app/data/licenses/',
                          'cpu': '_internal/worker-assets/licenses/'}[e.profile]
                require(target == prefix + name, BAD_BUNDLE)
        require(review.inventory.get(target.casefold()) == (target, e.sha256), BAD_BUNDLE)
    elif kind == 'row-hashes':
        # 逐列比對來源狀態與實物，更新整檔摘要不足以通過。
        payload = safe_json(stable_path(root, path))
        required_rows = map_hashes(payload.get('rows'), 'path', 'sha256', BAD_ROWS)
        require(required_rows and required_rows == review.origin
                and all(review.inventory.get(k) == v for k, v in required_rows.items()), BAD_ROWS)
    elif kind == 'native-sha':
        # 每個已觀測的原生檔都須能對回候選的同一路徑與摘要。
        pairs = observed_hashes(safe_json(stable_path(root, path)))
        require(all(review.native.get(k, (None, None))[1] == sha for k, sha in pairs.items()), BAD_NATIVE)
    elif kind == 'review-derived':
        check_review_derived(safe_json(stable_path(root, path)), x, review)
    elif kind == 'decision-archive':
        # 決定必須引用固定存檔，避免隨 STATUS 改寫而失去稽核基準。
        require(DECISION.fullmatch(path), BAD_ARCHIVE)
    elif kind == 'catalog-source':
        # 目錄須同時綁定 X 與對應 profile 的候選審閱。
        require(path in catalogs, BAD_CATALOG)
        data = catalogs[path]
        ref = data.get('source_review', data.get('basis'))
        require(data.get('source_commit') == x and isinstance(ref, dict)
                and (ref.get('path'), ref.get('sha256')) == (review.path, review.sha256), BAD_CATALOG)
    elif kind == 'x-tree-blob':
        # 工作樹摘要用來驗輸入，只有本機 X 的 Git 樹核對能證明該 blob 確實屬於 X。
        require(is_hex(row['git_blob'], 40) and worktree_blob_id(stable_path(root, path)) == row['git_blob'], BAD_GIT)
        if not git:
            return SKIP, '未啟用本地 Git 樹核對'
        git_blob(root, x, path, row['git_blob'], e.sha256)
    return PASS, None


def audit(root, manifest, *, git=False, requested_x=None):
    root = root.resolve()
    require(isinstance(manifest, dict) and set(manifest) == MANIFEST_FIELDS
            and type(manifest['schema_version']) is int and manifest['schema_version'] == 1)
    x = manifest['source_commit']
    require(is_hex(x, 40) and (requested_x is None or requested_x == x))
    require(set(manifest['reviews']) == {'base', 'cpu'} and isinstance(manifest['rows'], list))
    evidence, catalogs, open_entries, registry = enumerate_evidence(root)
    results = []
    reviews = {}
    for profile, ref in manifest['reviews'].items():
        try:
            require(set(ref) == {'path', 'sha256'})
            reviews[profile] = review_from(root, ref, x, profile)
            status, reason = PASS, None
        except AuditError as exc:
            status, reason = FAIL, str(exc)
        except (AttributeError, KeyError, TypeError, ValueError):
            status, reason = FAIL, BAD_REVIEW
        results.append(dict(profile=profile, owner='候選審閱', location='/reviews',
                            path=ref.get('path') if isinstance(ref, dict) else None,
                            sha256=ref.get('sha256') if isinstance(ref, dict) else None,
                            status=status, reason=reason, blocking=True))
        same = registry['profiles'][profile]['source_commit'] == x
        results.append(dict(profile=profile, owner=REGISTRY, location='/source_commit', path=REGISTRY,
                            status=PASS if same else FAIL, reason=None if same else '登記表的來源提交不是指定候選',
                            blocking=True))
    rows = {}
    duplicates = set()
    for row in manifest['rows']:
        require(isinstance(row, dict))
        key = tuple(row.get(k) for k in ('profile', 'owner', 'location'))
        require(key[0] in ('base', 'cpu') and all(isinstance(v, str) and v for v in key) and key[2].startswith('/'))
        if key in rows:
            duplicates.add(key)
        rows[key] = row
    existing = set()
    for e in evidence:
        row = rows.get(e.key, {})
        try:
            require(e.key not in existing and e.key not in duplicates, BAD_DUPLICATE)
            if not e.blocking and not row:
                status, reason = SKIP, '開放條目只記錄，不要求綁定'
            else:
                require(bool(row), BAD_MISSING)
                status, reason = apply_rule(e, row, root, x, reviews.get(e.profile), catalogs, git=git)
        except AuditError as exc:
            status, reason = FAIL, str(exc)
        except (AttributeError, KeyError, TypeError, ValueError, OSError):
            status, reason = FAIL, BAD_INPUT
        existing.add(e.key)
        results.append(dict(profile=e.profile, owner=e.owner, location=e.location, path=e.path, sha256=e.sha256,
                            rule=row.get('rule'), status=status, reason=reason, blocking=e.blocking,
                            **{k: row[k] for k in ('bundle_path', 'git_blob') if k in row}))
    for profile, owner in open_entries:
        if not any(e.profile == profile and e.owner == owner for e in evidence):
            results.append(dict(profile=profile, owner=owner, location='/evidence', status=SKIP,
                                reason='開放條目尚無證據', blocking=False))
    for profile, owner, location in sorted(rows.keys() - existing):
        results.append(dict(profile=profile, owner=owner, location=location, status=FAIL, reason=BAD_EXTRA, blocking=True))
    summary = {name: sum(row['status'] == status for row in results)
               for name, status in (('passed', PASS), ('failed', FAIL), ('skipped', SKIP))}
    return dict(schema_version=1, source_commit=x, git=git,
                accepted=not any(row['status'] == FAIL and row['blocking'] for row in results),
                completed=all(row['status'] == PASS for row in results if row['blocking']),
                summary=summary, rows=results)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog='退出碼：0 通過、1 不接受、2 輸入錯誤、3 未完成。'
               '指定 --report-only 時，輸入結構有效即退出 0，請以報告中的判定為準。',
    )
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--x', help='另由呼叫端明確指定預期候選，須與清單相同')
    parser.add_argument('--git', action='store_true', help='檢查本機 X Git 樹；缺少物件時拒絕，不補抓')
    parser.add_argument('--report-only', action='store_true', help='只取報告，結構有效即退出 0，保留未完成或失敗判定')
    args = parser.parse_args()
    try:
        result = audit(args.root, safe_json(args.manifest), git=args.git, requested_x=args.x)
    except (AuditError, AttributeError, KeyError, TypeError, ValueError, OSError, RecursionError) as exc:
        parser.exit(2, (str(exc) if isinstance(exc, AuditError) else BAD_INPUT) + '\n')
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    summary = result['summary']
    state = '未完成' if not result['completed'] else '完成'
    print(f"稽核{state}。通過 {summary['passed']}，失敗 {summary['failed']}，未執行 {summary['skipped']}。",
          file=sys.stderr)
    if args.report_only:
        return 0
    if not result['accepted']:
        return 1
    return 0 if result['completed'] else INCOMPLETE


if __name__ == '__main__':
    raise SystemExit(main())
