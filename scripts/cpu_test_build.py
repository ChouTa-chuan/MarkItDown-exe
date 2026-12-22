"""B3-12a：CPU 測試包的計畫檢查與拒絕路徑（只報告，不上傳）。

責任：在受保護 `main` 的手動執行中，確認候選提交 X、開啟提交 S 與 base、cpu 兩份來源審閱
全部符合預期；用 `redistribution_gates.assess` 讀出四個旗標，依固定順序精確比對後寫出報告 JSON。

限制：
- 本模組不建置、不簽署、不呼叫 GitHub API、不上傳任何檔案。上傳與授權流程留待 B3-13。
- `CPU_PUBLIC_UPLOAD_ENABLED` 是受版控的原始碼常數，只能由另行授權的 PR 修改。環境變數、
  workflow 輸入與 GitHub Environment 都不能改變它；本模組也不讀取任何同名環境變數。
- 即使常數被改為 True，仍需要一份與本次 X、S 相符的授權紀錄，否則拒絕。

設計原因：把「是否允許公開」集中在一個常數與一份授權紀錄，避免從分支、輸入或環境變數偽造公開路徑。
舊 B1b 的候選 b17d51… 會被直接拒絕，避免 B3 誤用舊基準。
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys

import redistribution_gates as gates

ROOT = Path(__file__).resolve().parents[1]
# 原始碼常數：唯一的公開開關。測試會以 AST 讀取此行，確認它是字面值 False。
CPU_PUBLIC_UPLOAD_ENABLED = False
MAIN_REF = 'refs/heads/main'
EVENT = 'workflow_dispatch'
RUN_ATTEMPT = '1'
# 舊 B1b 的固定候選。B3 的 CPU 候選必須是 B3-9 重新固定的 X，不能沿用這個提交。
LEGACY_B1B_CANDIDATE = 'b17d51bc99f8402f16b99f98bbe3b3370530bc6c'
PROFILES = ('base', 'cpu')
REVIEW_FILES = {'base': 'base-source-review.json', 'cpu': 'cpu-source-review.json'}
# 固定順序：比對時依此順序逐一檢查，避免只比集合而漏掉型別或順序錯誤。
FLAG_ORDER = ('runtime_sbom_complete', 'runtime_sbom_disclosed', 'redistribution_approved', 'release_ready')
# 預期旗標依 profile 分開釘住：base 於 2026-12-22 依使用者決定關閉 base-clean-machine-manual，release_ready 為 True；
# cpu 的 cpu-clean-machine-manual 仍為 open，release_ready 維持 False。兩者皆不代表可上傳或已簽署。
EXPECTED_FLAGS = {'base': (False, True, True, True), 'cpu': (False, True, True, False)}
# 授權紀錄的最小形狀；正式格式在 B3-13 定稿。目前這個檔不存在，所以任何情況下都拒絕公開。
AUTHORIZATION_PATH = 'packaging/cpu-test-channel/upload-authorization.json'
AUTHORIZATION_KEYS = {'check', 'schema_version', 'candidate', 'control', 'decision_source'}
SCHEMA_VERSION = 1


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def check_trigger(ref, event, run_attempt):
    """只接受受保護 main 的手動執行、第一次嘗試；重跑與其他事件一律拒絕。"""
    require(ref == MAIN_REF, 'CPU test build plan requires refs/heads/main')
    require(event == EVENT, 'CPU test build plan requires a manual workflow_dispatch event')
    require(run_attempt == RUN_ATTEMPT, 'CPU test build plan cannot be rerun')


def check_commits(candidate, control, github_sha):
    """X 與 S 必須是完整 40 位小寫 SHA；S 必須是本次 workflow 的 GITHUB_SHA。"""
    for label, value in (('candidate', candidate), ('control', control)):
        require(isinstance(value, str) and re.fullmatch('[0-9a-f]{40}', value), 'Invalid '+label+' commit')
    require(candidate != LEGACY_B1B_CANDIDATE, 'Legacy B1b baseline cannot be the CPU candidate')
    require(github_sha == control, 'Control commit differs from the workflow commit')


# observe 允許審閱目錄內的兩個說明檔（b3-9-x-review 目錄實際有這兩個檔）。它們只是說明與清單，observe 不讀取其內容；
# 其他任何額外檔案仍拒絕。make_plan 不接受這兩個檔，維持原本的嚴格規則。
OBSERVE_EXTRA_REVIEW_FILES = ('README.md', 'manifest.json')


def check_review_dir(review_dir, extra=()):
    """審閱目錄必須恰好包含兩份來源審閱；缺一份，或多出 extra 以外的檔案都拒絕。extra 只放行列出的名稱。"""
    review_dir = Path(review_dir)
    require(review_dir.is_dir() and not review_dir.is_symlink(), 'Review directory is missing or linked')
    expected = set(REVIEW_FILES.values())
    allowed = expected | set(extra)
    names = {p.name for p in review_dir.iterdir()}
    require(not expected - names, 'Missing review file: '+', '.join(sorted(expected - names)))
    require(not names - allowed, 'Unexpected review file: '+', '.join(sorted(names - allowed)))
    for name in expected | (names & set(extra)):
        path = review_dir/name
        require(path.is_file() and not path.is_symlink(), 'Review file is not a regular file: '+name)


def read_review(review_dir, profile, expected_sha, candidate):
    """先核對 SHA-256 再解析，避免被竄改的檔案進入後續判定；再核對 profile 與 X。"""
    path = Path(review_dir)/REVIEW_FILES[profile]
    require(digest(path) == expected_sha, 'Review SHA-256 differs for '+profile)
    report = gates.read_json(path)
    require(report.get('profile') == profile, 'Review profile differs from the expected profile: '+profile)
    require(report.get('selection', {}).get('source_commit') == candidate,
            'Review source differs from the expected candidate: '+profile)
    return report


def assess_profile(report, profile, candidate, registry, root):
    """用 redistribution_gates.assess 讀四旗標；型別必須是 bool，且依固定順序與預期向量精確比對。"""
    result = gates.assess(report, registry, root=root)
    require(result.get('profile') == profile and result.get('source_commit') == candidate,
            'Gate result identity differs: '+profile)
    flags = {}
    for key in FLAG_ORDER:
        value = result.get(key)
        require(type(value) is bool, 'Gate flag is not a boolean: '+profile+'/'+key)
        flags[key] = value
    require(tuple(flags[k] for k in FLAG_ORDER) == EXPECTED_FLAGS[profile],
            'Gate flags differ from the expected vector: '+profile)
    return flags


def upload_authorized(candidate, control, path):
    """授權紀錄必須存在、形狀完整，且綁定本次 X 與 S；缺任何一項都視為未授權。

    格式只是暫定，正式格式與「授權只能消費一次」的記錄留待 B3-13 定稿；此處尚未建模一次性消費。
    """
    path = Path(path)
    if not path.is_file() or path.is_symlink():
        return False
    data = gates.read_json(path)
    if not isinstance(data, dict) or set(data) != AUTHORIZATION_KEYS:
        return False
    return (data['check'] == 'cpu-test-upload-authorization' and data['schema_version'] == SCHEMA_VERSION
            and data['candidate'] == candidate and data['control'] == control
            and isinstance(data['decision_source'], str) and data['decision_source'] != '')


def publish_allowed(candidate, control, authorization_path):
    """結果只由常數決定；常數為 True 時仍須有有效授權紀錄，否則直接拋錯而不是回報 False。"""
    if not CPU_PUBLIC_UPLOAD_ENABLED:
        return False
    require(upload_authorized(candidate, control, authorization_path),
            'CPU upload is enabled but no valid authorization record matches this candidate')
    return True


def make_plan(*, ref, event, run_attempt, github_sha, candidate, control, review_dir, review_sha256,
              root=ROOT, registry_path=gates.REGISTRY, authorization_path=None):
    """依序檢查觸發、提交、審閱檔與旗標，全部通過後才組報告。任何一步失敗都拋出 ValueError。"""
    check_trigger(ref, event, run_attempt)
    check_commits(candidate, control, github_sha)
    require(isinstance(review_sha256, dict) and set(review_sha256) == set(PROFILES), 'Expected SHA-256 for base and cpu')
    check_review_dir(review_dir)
    # 先把兩份審閱都核對 SHA 並解析，才開始評估；任一份不符就不會留下半套結果。
    reports = {profile: read_review(review_dir, profile, review_sha256[profile], candidate) for profile in PROFILES}
    registry = gates.read_json(registry_path)
    profiles = {}
    for profile in PROFILES:
        flags = assess_profile(reports[profile], profile, candidate, registry, root)
        profiles[profile] = dict(review_file=REVIEW_FILES[profile], review_sha256=review_sha256[profile], flags=flags)
    allowed = publish_allowed(candidate, control, authorization_path or (Path(root)/AUTHORIZATION_PATH))
    return dict(check='cpu-test-build-plan', schema_version=SCHEMA_VERSION,
                candidate_source=candidate, control_source=control,
                trigger=dict(ref=ref, event=event, run_attempt=run_attempt),
                registry_sha256=digest(registry_path), profiles=profiles,
                public_upload_enabled=CPU_PUBLIC_UPLOAD_ENABLED, publish_allowed=allowed,
                scope='計畫與拒絕路徑報告；未建置、未簽署、未上傳任何產品檔案')


def main(argv=None, environ=None):
    """命令列入口。沒有任何參數能開啟公開；未知參數（例如 --publish）由 argparse 直接拒絕。"""
    environ = os.environ if environ is None else environ
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--review-dir', required=True, type=Path)
    parser.add_argument('--base-review-sha', required=True)
    parser.add_argument('--cpu-review-sha', required=True)
    parser.add_argument('--candidate', required=True)
    parser.add_argument('--control', required=True)
    parser.add_argument('--report', required=True, type=Path)
    try:
        args = parser.parse_args(argv)
        require(not args.report.exists() and not args.report.is_symlink(), 'Report output must be new')
        plan = make_plan(ref=environ.get('GITHUB_REF', ''), event=environ.get('GITHUB_EVENT_NAME', ''),
                         run_attempt=environ.get('GITHUB_RUN_ATTEMPT', ''), github_sha=environ.get('GITHUB_SHA', ''),
                         candidate=args.candidate, control=args.control, review_dir=args.review_dir,
                         review_sha256=dict(base=args.base_review_sha, cpu=args.cpu_review_sha))
        with args.report.open('x', encoding='utf-8', newline='\n') as stream:
            stream.write(json.dumps(plan, ensure_ascii=False, indent=2)+'\n')
    except Exception as exc:
        # 拒絕時只輸出類型與訊息，不輸出環境變數或審閱內容；退出碼非零。
        print('CPU 測試包計畫被拒絕：'+type(exc).__name__+': '+str(exc), file=sys.stderr)
        return 1
    return 0


# B3-12f3：只報告的觀測。
# 與 make_plan 不同：make_plan 旗標不符就拋錯（拒絕），observe 把實際向量與阻擋條目寫進報告，
# 讓協調者看到目前 gates 真正的結果。observe 不改 EXPECTED_FLAGS、不改 make_plan 的比對，也沒有任何上傳或公開動作。
# 報告的 publish_allowed 是字面值 False，不讀取任何開關、環境變數或授權紀錄。
OBSERVE_CHECK = 'cpu-test-build-observe'


def observe(*, candidate, control, review_dir, review_sha256, root=ROOT, registry_path=gates.REGISTRY):
    """回傳實際旗標與預期向量的比對報告；任何審閱的 SHA、身分或提交格式不符仍直接拒絕（與 make_plan 相同的 fail-closed）。

    eligible 只在 base 與 cpu 兩份的實際向量逐位等於 EXPECTED_FLAGS、且每個值都是 bool 時為 True。
    阻擋條目來自 gates.assess 的 blocked_by_gate，原樣記錄，不推斷。
    """
    check_commits(candidate, control, control)
    require(isinstance(review_sha256, dict) and set(review_sha256) == set(PROFILES), 'Expected SHA-256 for base and cpu')
    check_review_dir(review_dir, OBSERVE_EXTRA_REVIEW_FILES)
    reports = {profile: read_review(review_dir, profile, review_sha256[profile], candidate) for profile in PROFILES}
    registry = gates.read_json(registry_path)
    profiles = {}
    for profile in PROFILES:
        result = gates.assess(reports[profile], registry, root=root)
        require(result.get('profile') == profile and result.get('source_commit') == candidate,
                'Gate result identity differs: '+profile)
        raw = [result.get(key) for key in FLAG_ORDER]
        # 非 bool 的值記為 None，並使 eligible 為 False；不把真值或假值強制轉換。
        vector = [value if type(value) is bool else None for value in raw]
        expected = list(EXPECTED_FLAGS[profile])
        blocked = result.get('blocked_by_gate')
        profiles[profile] = dict(review_file=REVIEW_FILES[profile], review_sha256=review_sha256[profile],
                                 actual=dict(zip(FLAG_ORDER, vector)), actual_vector=vector,
                                 expected_vector=expected,
                                 blocked_by_gate=blocked if isinstance(blocked, dict) else {},
                                 eligible=all(type(value) is bool for value in raw) and vector == expected)
    return dict(check=OBSERVE_CHECK, schema_version=SCHEMA_VERSION,
                candidate_source=candidate, control_source=control,
                registry_sha256=digest(registry_path), profiles=profiles,
                eligible=all(entry['eligible'] for entry in profiles.values()),
                public_upload_enabled=CPU_PUBLIC_UPLOAD_ENABLED, publish_allowed=False,
                scope='只報告實際旗標與阻擋條目；未建置、未簽署、未上傳任何產品，也不改變 EXPECTED_FLAGS')


if __name__ == '__main__':
    raise SystemExit(main())
