"""B3-12f4：固定候選（F7c 起為 Y，f411afa）的 CPU 與測試通道基本包文字報告（只報告，不上傳、不簽署）。

責任：在 hosted runner 上，把 X 建出的 cpu bundle、cpu ZIP 與測試通道基本包，分別與 X 保存的對照資料比對，
再以 cpu_test_build.observe 寫出旗標觀測。所有比較都呼叫 12f3 的公開函式（cpu_content_equivalence）與
retain_candidate_provenance 的還原函式；本腳本只負責綁定輸入、收集每項結果並寫出一份文字報告。

限制：
- 本腳本不建置、不簽署、不上傳任何產品；報告中的 publish_allowed 來自 observe，恆為 False。
- X 的 cpu ZIP 描述檔未保存，ZIP 只做內部一致性檢查（compare_cpu_archive），報告會明列此限制。
- 任何一項未通過，退出碼為 1；報告仍會寫出供人檢視。工作流會因此停止，不上傳簽署用紀錄。
- 重建的 provenance 由工作流以 GITHUB_SHA=X 產生，因此其 source_commit 是 X；控制端提交另以 --control 記錄。

設計原因：
- 審閱的 SHA-256 寫死在本檔（來源：docs/development-records/runs/f7a-y-review-2026-12-21/manifest.json），
  不採用輸入檔自帶的雜湊，避免拿到錯誤審閱時自我背書。
- 報告只寫固定格式的中文結論與數字，不輸出審閱或產物內容。
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cpu_content_equivalence as equivalence  # noqa: E402
import cpu_test_build  # noqa: E402
import retain_candidate_provenance as retained  # noqa: E402
from python_archive_inventory import zip_members  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
# 固定候選 Y（f411afa，與 base_test_build.SOURCE、windows-cpu-test-catalog.yml 的 checkout 相同；測試會核對字面值）。
CANDIDATE = 'f411afaa50c3d5358b28c6ff6e5017cbd524e118'
REVIEW_DIR = ROOT / 'docs/development-records/runs/f7a-y-review-2026-12-21'
# 來源：REVIEW_DIR/manifest.json 的 files 清單（base-source-review.json、cpu-source-review.json）。
REVIEW_SHA256 = {
    'base': '28629a5dae40eb2bdd3eed3785846b83b1c50914ecf204b105b0555f788a2128',
    'cpu': '6b62eeda8276851da8d3a1538f5e82b1ea907edf5c663ec7be9b4b2a46779dfd',
}
REVIEW_FILES = {'base': 'base-source-review.json', 'cpu': 'cpu-source-review.json'}
# 與 packager 產物相同的檔名（scripts/package_cpu_worker.py）。
ZIP_NAME = 'onnx-cpu-ocr-development.zip'
DESCRIPTOR_NAME = 'component.json'
HEX40 = re.compile(r'[0-9a-f]{40}')
SUMMARY_KEYS = ('counts', 'members', 'added_pure_modules', 'changed_files', 'key_sha256')
CHECK_LABELS = {
    'bind-cpu': 'X 保存的 cpu provenance 原件與審閱綁定',
    'bind-base': 'X 保存的 base provenance 原件與審閱綁定',
    'subset-cpu': 'X 保存的 cpu 子集還原與審閱一致',
    'subset-base': 'X 保存的 base 子集還原與審閱一致',
    'bundle-cpu': 'cpu bundle 重建與 X 完整 inventory 逐項對照',
    'archive-cpu': 'cpu ZIP 內部一致性（與同次重建 bundle 比對）',
    'structure-base': '測試通道基本包與 X 正式基本包的結構對照',
    'observe': '旗標觀測（cpu_test_build.observe，預期 base (F,T,T,T)、cpu (F,T,T,F)）',
}


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def load_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def brief(result):
    """把比對結果濃縮成一行摘要；只取固定鍵，避免把大型清單寫進報告。"""
    parts = []
    for key in SUMMARY_KEYS:
        if key not in result:
            continue
        value = result[key]
        if isinstance(value, (list, tuple)):
            parts.append(f'{key}={len(value)}')
        elif isinstance(value, dict):
            parts.append(key + '=' + ','.join(f'{k}:{v}' for k, v in value.items()))
        else:
            parts.append(f'{key}={str(value)[:16]}')
    return '；'.join(parts)


def run(args):
    """執行所有檢查並回傳 (結果列表, 觀測結果或 None, 補充資訊)。每一項獨立記錄成功或失敗，失敗不拋出。"""
    results = []
    info = {}

    def step(key, fn):
        try:
            value = fn()
            results.append((key, True, brief(value) if isinstance(value, dict) else ''))
            return value
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            # 只記錄固定字串的錯誤訊息；任何例外都視為未通過，不繼續用不完整的輸入。
            results.append((key, False, str(exc) or type(exc).__name__))
            return None

    reviews = {}
    for profile in ('base', 'cpu'):
        path = REVIEW_DIR / REVIEW_FILES[profile]

        def load(profile=profile, path=path):
            if sha256_file(path) != REVIEW_SHA256[profile]:
                raise ValueError('審閱檔 SHA-256 與寫死的值不符：' + profile)
            return retained.load_review(path, profile, CANDIDATE)
        reviews[profile] = step(f'review-{profile}', load)
    if None in reviews.values():
        return results, None, info

    raws, subsets = {}, {}
    for profile in ('base', 'cpu'):
        raw = args.retained / 'raw' / f'{profile}-bundle-provenance.json'
        subset_file = args.retained / 'subsets' / f'retained-{profile}-subsets.json'
        step(f'bind-{profile}', lambda p=profile, r=raw: retained.extract_subset(r, reviews[p], p, CANDIDATE))
        subsets[profile] = step(f'subset-{profile}', lambda p=profile, f=subset_file:
                                retained.restore_file(f, REVIEW_DIR / REVIEW_FILES[p], p, CANDIDATE))

    rebuilt_cpu = step('rebuilt-cpu-load', lambda: load_json(args.cpu_provenance))
    rebuilt_base = step('rebuilt-base-load', lambda: load_json(args.base_provenance))
    if subsets.get('cpu') and rebuilt_cpu is not None:
        bundle = step('bundle-cpu', lambda: equivalence.compare_cpu_bundle(
            args.cpu_bundle, rebuilt_cpu, subsets['cpu'], reviews['cpu'], source=CANDIDATE))
        if bundle is not None:
            # 只保留路徑與大小，供報告列出允許的生成檔差異；不輸出雜湊以外的內容。
            info['changed_generated'] = [(row['path'], row['original']['bytes'], row['rebuilt']['bytes'])
                                         for row in bundle['changed_generated_files']]
        zip_path = args.cpu_package / ZIP_NAME
        descriptor = step('descriptor-load', lambda: load_json(args.cpu_package / DESCRIPTOR_NAME))
        if descriptor is not None:
            step('archive-cpu', lambda: equivalence.compare_cpu_archive(
                zip_path, descriptor, rebuilt_cpu['candidate_inventory']['files']))
        # 報告用的數字只在 ZIP 與 inventory 都讀得到時填入；讀取失敗不影響上方已記錄的未通過結果。
        try:
            info['zip_members'] = len(zip_members(zip_path))
            info['inventory_files'] = len(rebuilt_cpu['candidate_inventory']['files'])
            info['zip_sha256'] = sha256_file(zip_path)
        except (OSError, ValueError, KeyError, TypeError):
            pass
    if subsets.get('base') and rebuilt_base is not None:
        step('structure-base', lambda: equivalence.compare_test_channel_base(
            args.base_bundle, rebuilt_base, subsets['base'], reviews['base'], source=CANDIDATE))

    observed = step('observe', lambda: cpu_test_build.observe(
        candidate=CANDIDATE, control=args.control, review_dir=REVIEW_DIR, review_sha256=REVIEW_SHA256))
    return results, observed, info


def render(args, results, observed, info):
    """寫出固定格式的中文文字報告；結論與每項結果都可由人工逐行核對。"""
    failed = [key for key, ok, _ in results if not ok]
    lines = ['固定候選 X 的 CPU 與測試通道基本包對照報告（只報告，不上傳、不簽署）',
             f'候選來源（X）：{CANDIDATE}',
             f'控制端提交（本工作流的 main 提交）：{args.control}',
             f'審閱 SHA-256：base {REVIEW_SHA256["base"]}；cpu {REVIEW_SHA256["cpu"]}',
             '',
             '檢查結果：']
    for index, (key, ok, detail) in enumerate(results, 1):
        label = CHECK_LABELS.get(key, key)
        status = '通過' if ok else '未通過'
        tail = f'：{detail}' if detail else ''
        lines.append(f'{index}. [{status}] {label}{tail}')
    lines.append('')
    lines.append('總結：' + ('全部檢查通過' if not failed else f'未通過 {len(failed)} 項（{", ".join(failed)}）'))
    lines.append('')
    lines.append('旗標觀測（cpu_test_build.observe）：')
    if observed is None:
        lines.append('- 未取得（審閱或輸入未通過，見上方）')
    else:
        for profile, entry in observed['profiles'].items():
            lines.append(f'- {profile}：實際 {entry["actual_vector"]}，預期 {entry["expected_vector"]}，'
                         f'eligible={entry["eligible"]}')
            for name, blocked in sorted(entry['blocked_by_gate'].items()):
                lines.append(f'  阻擋 {name}：{blocked}')
        lines.append(f'- 整體 eligible：{observed["eligible"]}')
    lines.append(f'publish_allowed：{False}（本報告不授權任何上傳；上傳另待使用者授權與 B3-13）')
    lines.append('')
    lines.append('已知限制與差異說明：')
    if 'zip_members' in info:
        extra = info['zip_members'] - info['inventory_files']
        lines.append(f'- CPU ZIP 成員 {info["zip_members"]} 個，重建 bundle inventory {info["inventory_files"]} 個，'
                     f'差 {extra} 個（NOTICE.txt，比對時已扣除並要求恰好一份）。12b2 紀錄的 741 個即此口徑。')
        lines.append(f'- 本次 ZIP sha256：{info["zip_sha256"]}（X 的 ZIP 與描述檔未保存，無法逐位元組比對）。')
    for path, original_bytes, rebuilt_bytes in info.get('changed_generated', [])[:20]:
        lines.append(f'- 允許的生成檔差異：{path}（X {original_bytes} bytes，重建 {rebuilt_bytes} bytes）')
    lines.append('- X 的 cpu ZIP 描述檔未保存，ZIP 只做內部一致性檢查。')
    lines.append('- 測試通道 PYZ 內容未解析；公鑰綁定為間接證明（PYZ 模組指紋與 test_channel.py 相同，'
                 '且其公鑰與簽署端相同）。')
    lines.append('- 重建 provenance 以 GITHUB_SHA=X 產生，source_commit 為 X；實際執行的控制端提交見上。')
    lines.append('- build-profile.json 只能確認 test_channel 為 cpu-test 且內容已改變，X 的值未保存。')
    return '\n'.join(lines) + '\n'


def parse(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--candidate', required=True)
    parser.add_argument('--control', required=True)
    parser.add_argument('--retained', required=True, type=Path, help='下載的 retained-candidate-provenance 根目錄')
    parser.add_argument('--cpu-bundle', required=True, type=Path)
    parser.add_argument('--cpu-provenance', required=True, type=Path)
    parser.add_argument('--cpu-package', required=True, type=Path, help='含 onnx-cpu-ocr-development.zip 與 component.json')
    parser.add_argument('--base-bundle', required=True, type=Path)
    parser.add_argument('--base-provenance', required=True, type=Path)
    parser.add_argument('--report', required=True, type=Path, help='必須是新檔案')
    return parser.parse_args(argv)


def main(argv=None):
    args = parse(sys.argv[1:] if argv is None else argv)
    if args.candidate != CANDIDATE:
        print('候選來源必須是固定候選 X，拒絕其他提交', file=sys.stderr)
        return 2
    if not HEX40.fullmatch(args.control):
        print('控制端提交必須是 40 位小寫十六進位字元', file=sys.stderr)
        return 2
    if args.report.exists() or args.report.is_symlink():
        print('報告輸出必須是新檔案', file=sys.stderr)
        return 2
    results, observed, info = run(args)
    text = render(args, results, observed, info)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(text)
    print(text, end='')
    return 0 if results and all(ok for _, ok, _ in results) and observed and observed['eligible'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
