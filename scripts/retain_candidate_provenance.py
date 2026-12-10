"""B3-9b2a：從 hosted 的 bundle-provenance.json 保存可離線驗證的子集（只存 metadata，不存產品）。

責任與設計原因：
- hosted artifact 2026-12-17 到期；來源審閱只固定了完整 candidate_inventory 與 python_archives.pure_modules
  的雜湊（inventory_sha256、pure_modules_sha256），並未內嵌完整清單。因此本腳本只保留這兩個子集，
  用與 candidate_review.py 完全相同的 canonical JSON 與 SHA-256 重算，確認與審閱一致後才輸出。
- 驗證採失敗關閉：任何一項不符（檔案雜湊、profile、source_commit、子集雜湊、分片）都拒絕，錯誤字串固定，
  不截斷、不猜測、不以部分資料輸出。
- 子集以 gzip+base64 分片。Checks 註解每則有大小上限，且每步只放少量則數，因此分片可能超過單一步的
  註解容量；完整內容一律寫入 retained-<profile>-subsets.json，註解只是鏡像。
- 本腳本不建置、不解壓、不讀取 Setup／worker／模型；輸入只有一份 provenance JSON 與一份已入庫的審閱 JSON。
- 只讀取 JSON 與位元組，不執行其中內容；所有輸入都有大小上限，避免惡意或損毀檔案耗盡資源。
"""
import argparse
import base64
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys

# 直接重用 candidate_review 的 canonical 與 build_provenance 的檔案雜湊，確保位元組規則與審閱當初一致。
from candidate_review import canonical
from build_provenance import sha256 as file_sha256

PROFILES = ('base', 'cpu')
CHECK = 'retained-candidate-provenance'
PART_CHECK = 'retained-candidate-provenance-part'
SCHEMA_VERSION = 1
# 與 candidate_review.MAX_SOURCE_REPORT 相同：cpu 完整 provenance 約 10 MB，上限留有餘裕。
MAX_PROVENANCE = 16 * 1024 * 1024
MAX_REVIEW = 4 * 1024 * 1024
# 子集必然不大於完整 provenance，上限與它相同（cpu 子集實測超過 8 MB，原 8 MB 上限導致還原失敗）。
MAX_SUBSET = MAX_PROVENANCE
# 每則分片的 data 長度與 candidate_review.PART_SIZE 相同，整則訊息仍遠低於 3800 位元組。
PART_SIZE = 2900
ANNOTATION_LIMIT = 3800
NOTICES_PER_STEP = 8
FLAGS = ('redistribution_approved', 'release_ready', 'runtime_sbom_complete')

# 固定錯誤字串：CI 日誌與測試都以這些字串判斷拒絕原因，不得隨意改寫。
E_SOURCE = 'Source commit must be a full 40-character lowercase hex SHA'
E_PROFILE = 'Profile must be base or cpu'
E_FILE_SIZE = 'Input is missing, linked or oversized'
E_REVIEW = 'Review is not an accepted candidate source-review for the selected profile and source'
E_PROV_SHA = 'Provenance file sha256 differs from the reviewed provenance_report_sha256'
E_PROV_IDENTITY = 'Provenance is not the accepted report for the selected profile and source'
E_PROV_FLAGS = 'Provenance grants product approval or is not accepted'
E_INVENTORY = 'Candidate inventory sha256 differs from the reviewed inventory_sha256'
E_PURE = 'Pure modules sha256 differs from the reviewed pure_modules_sha256'
E_PARTS = 'Retained parts are missing, duplicated, or inconsistent'
E_PART_HASH = 'Retained parts sha256 mismatch after decoding'
E_PART_SIZE = 'Retained parts exceed the size limit'
E_RESTORE_IDENTITY = 'Restored subset identity differs from the selected profile and source'
E_OUTPUT = 'Output must be a new file'


def require(condition, message):
    """失敗關閉的唯一入口；訊息固定，呼叫端不得改寫。"""
    if not condition:
        raise ValueError(message)


def read_bounded(path, limit):
    """拒絕連結、非一般檔與超過上限的輸入，回傳位元組。"""
    path = Path(path)
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= limit, E_FILE_SIZE)
    return path.read_bytes()


def check_source(value):
    require(isinstance(value, str) and re.fullmatch('[0-9a-f]{40}', value) is not None, E_SOURCE)
    return value


def check_profile(value):
    require(value in PROFILES, E_PROFILE)
    return value


def load_review(path, profile, expected):
    """審閱必須是已接受、未核准產品的 base 或 cpu 來源審閱，且綁定同一完整 source_commit。"""
    review = json.loads(read_bounded(path, MAX_REVIEW).decode('utf-8'))
    require(review.get('check') == 'candidate-source-review' and review.get('schema_version') == 1
            and review.get('accepted') is True and review.get('profile') == profile
            and review.get('selection', {}).get('source_commit') == expected, E_REVIEW)
    require(all(review.get(flag) is False for flag in FLAGS), E_REVIEW)
    for key in ('provenance_report_sha256', 'inventory_sha256', 'pure_modules_sha256'):
        require(isinstance(review.get(key), str) and re.fullmatch('[0-9a-f]{64}', review[key]) is not None, E_REVIEW)
    return review


def extract_subset(provenance_path, review, profile, expected):
    """核對檔案與審閱的三個雜湊後，只取 candidate_inventory 與 python_archives.pure_modules。

    雜湊方法與 candidate_review.make_review 相同：整個物件以 canonical() 序列化後取 SHA-256。
    """
    raw = read_bounded(provenance_path, MAX_PROVENANCE)
    require(hashlib.sha256(raw).hexdigest() == review['provenance_report_sha256'], E_PROV_SHA)
    # 上面以位元組雜湊確認檔案未變；這裡再以 build_provenance 的檔案雜湊交叉核對，避免雜湊函式誤用。
    require(file_sha256(provenance_path) == review['provenance_report_sha256'], E_PROV_SHA)
    report = json.loads(raw.decode('utf-8'))
    require(report.get('profile') == profile and report.get('source_commit') == expected
            and report.get('accepted') is True, E_PROV_IDENTITY)
    require(all(report.get(flag) is False for flag in ('redistribution_approved', 'release_ready')), E_PROV_FLAGS)
    inventory = report['candidate_inventory']
    pure_modules = report['python_archives']['pure_modules']
    require(hashlib.sha256(canonical(inventory)).hexdigest() == review['inventory_sha256'], E_INVENTORY)
    require(hashlib.sha256(canonical(pure_modules)).hexdigest() == review['pure_modules_sha256'], E_PURE)
    return dict(check=CHECK, schema_version=SCHEMA_VERSION, profile=profile, source_commit=expected,
                provenance_report_sha256=review['provenance_report_sha256'],
                inventory_sha256=review['inventory_sha256'], pure_modules_sha256=review['pure_modules_sha256'],
                candidate_inventory=inventory, pure_modules=pure_modules)


def encode_parts(subset):
    """canonical JSON → gzip(mtime=0) → base64 → 每片 2900 字元；分片宣告總數與內容雜湊。"""
    raw = canonical(subset)
    encoded = base64.b64encode(gzip.compress(raw, mtime=0)).decode('ascii')
    total = (len(encoded) + PART_SIZE - 1) // PART_SIZE
    digest = hashlib.sha256(raw).hexdigest()
    return [dict(check=PART_CHECK, schema_version=SCHEMA_VERSION, profile=subset['profile'],
                 source_commit=subset['source_commit'], sha256=digest, part=i + 1, parts=total,
                 encoding='gzip+base64', data=encoded[i * PART_SIZE:(i + 1) * PART_SIZE])
            for i in range(total)]


def decode_parts(parts, profile, expected):
    """離線還原：分片必須完整、不重複、宣告一致；解壓與原文都有大小限制，雜湊與身分不符即拒絕。"""
    check_profile(profile)
    check_source(expected)
    require(isinstance(parts, list) and parts and all(isinstance(p, dict) for p in parts), E_PARTS)
    first = parts[0]
    keys = ('check', 'schema_version', 'profile', 'source_commit', 'sha256', 'parts', 'encoding')
    require(first.get('check') == PART_CHECK and first.get('schema_version') == SCHEMA_VERSION
            and first.get('encoding') == 'gzip+base64' and type(first.get('parts')) is int
            and first.get('parts') == len(parts)
            and {p.get('part') for p in parts} == set(range(1, len(parts) + 1))
            and len(parts) == len({p.get('part') for p in parts})
            and all(all(p.get(k) == first.get(k) for k in keys) for p in parts), E_PARTS)
    require(first['profile'] == profile and first['source_commit'] == expected, E_RESTORE_IDENTITY)
    text = ''.join(p['data'] for p in sorted(parts, key=lambda p: p['part']))
    require(len(text) <= (MAX_SUBSET * 4) // 3 + 4 and all(isinstance(p['data'], str) for p in parts), E_PART_SIZE)
    try:
        compressed = base64.b64decode(text, validate=True)
        with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as stream:
            raw = stream.read(MAX_SUBSET + 1)
    except (ValueError, OSError, EOFError) as error:
        raise ValueError(E_PART_HASH) from error
    require(len(raw) <= MAX_SUBSET and hashlib.sha256(raw).hexdigest() == first['sha256'], E_PART_HASH)
    subset = json.loads(raw.decode('utf-8'))
    require(subset.get('check') == CHECK and subset.get('schema_version') == SCHEMA_VERSION
            and subset.get('profile') == profile and subset.get('source_commit') == expected, E_RESTORE_IDENTITY)
    return subset


def restore_file(path, review_path, profile, expected):
    """讀取 retained-<profile>-subsets.json，重算並與審閱核對後回傳子集。"""
    record = json.loads(read_bounded(path, MAX_SUBSET * 2).decode('utf-8'))
    require(record.get('check') == CHECK and record.get('profile') == profile
            and record.get('source_commit') == expected, E_RESTORE_IDENTITY)
    subset = decode_parts(record['parts'], profile, expected)
    review = load_review(review_path, profile, expected)
    require(hashlib.sha256(canonical(subset['candidate_inventory'])).hexdigest() == review['inventory_sha256'],
            E_INVENTORY)
    require(hashlib.sha256(canonical(subset['pure_modules'])).hexdigest() == review['pure_modules_sha256'],
            E_PURE)
    require(subset['provenance_report_sha256'] == review['provenance_report_sha256'], E_RESTORE_IDENTITY)
    return subset


def notice_lines(parts, page):
    """每步最多八則註解；超過 ANNOTATION_LIMIT 的單則拒絕輸出，不截斷。"""
    lines = []
    for part in parts[page * NOTICES_PER_STEP:(page + 1) * NOTICES_PER_STEP]:
        message = json.dumps(part, ensure_ascii=False, separators=(',', ':'))
        require(len(message.encode('utf-8')) <= ANNOTATION_LIMIT, E_PART_SIZE)
        lines.append('::notice title=Retained candidate provenance::' + message)
    return lines


def write_new(path, data):
    path = Path(path)
    require(not path.exists() and not path.is_symlink(), E_OUTPUT)
    path.write_bytes(data)


def build(profile, provenance_path, review_path, expected, output_dir):
    """產生子集與分片檔；回傳摘要（不含內容）。"""
    check_profile(profile)
    check_source(expected)
    review = load_review(review_path, profile, expected)
    subset = extract_subset(provenance_path, review, profile, expected)
    parts = encode_parts(subset)
    raw = canonical(subset)
    record = dict(check=CHECK, schema_version=SCHEMA_VERSION, profile=profile, source_commit=expected,
                  sha256=hashlib.sha256(raw).hexdigest(), raw_bytes=len(raw), parts=parts,
                  scope='Preserved provenance subsets for offline review replay; not product approval')
    output = Path(output_dir)/f'retained-{profile}-subsets.json'
    write_new(output, (json.dumps(record, ensure_ascii=False, indent=1) + '\n').encode('utf-8'))
    return dict(profile=profile, raw_bytes=len(raw), parts=len(parts), output=str(output),
                notice_pages=(len(parts) + NOTICES_PER_STEP - 1) // NOTICES_PER_STEP)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--profile', required=True, type=check_profile)
    parser.add_argument('--provenance', type=Path, help='已下載的 bundle-provenance.json')
    parser.add_argument('--review', required=True, type=Path, help='庫內 X 的 source-review JSON')
    parser.add_argument('--expected-source', required=True, type=check_source)
    parser.add_argument('--output-dir', type=Path, help='寫入 retained-<profile>-subsets.json 的目錄')
    parser.add_argument('--annotate', action='store_true',
                        help='在 GitHub Actions 印出 Checks 註解；只印一步，完整內容以 artifact 為準')
    parser.add_argument('--page', type=int, default=0, help='Checks 註解的第幾步（每步八則）')
    parser.add_argument('--restore', type=Path, help='離線還原：讀 retained-<profile>-subsets.json 並印出摘要')
    args = parser.parse_args(argv)
    if args.restore:
        subset = restore_file(args.restore, args.review, args.profile, args.expected_source)
        print(json.dumps(dict(check='retained-candidate-provenance-restored', profile=args.profile,
                              inventory_entries=len(subset['candidate_inventory']['files']),
                              pure_modules=len(subset['pure_modules']))))
        return 0
    require(args.provenance is not None and args.output_dir is not None, E_FILE_SIZE)
    summary = build(args.profile, args.provenance, args.review, args.expected_source, args.output_dir)
    # 預設不印註解：實測子集約 30–85 片（11 步以上），單步只能放 8 則，部分註解會被誤讀為完整內容。
    if args.annotate and os.environ.get('GITHUB_ACTIONS') == 'true':
        record = json.loads(Path(summary['output']).read_text(encoding='utf-8'))
        for line in notice_lines(record['parts'], args.page):
            print(line)
    print(json.dumps(dict(check='retained-candidate-provenance-summary', **summary)))
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception as error:
        # 公開只顯示固定錯誤字串或例外型別，不輸出原始內容。
        message = str(error) if isinstance(error, ValueError) else type(error).__name__
        if os.environ.get('GITHUB_ACTIONS') == 'true':
            print('::error title=Retained candidate provenance failed::' + message.replace('%', '%25'))
        print(message, file=sys.stderr)
        raise SystemExit(1)
