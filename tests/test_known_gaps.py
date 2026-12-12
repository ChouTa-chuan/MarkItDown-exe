"""隨包已知缺口揭露檔（A13b）：必須與目錄推導一致、符合 A12c 的 accepted_gaps 格式，並有人讀說明。

為什麼要測「一致」：揭露檔由 scripts/known_gaps.py 從 A12 固定候選與元件目錄推導。目錄或候選一旦變動，
推導結果就與檔案不同，這裡會失敗，提醒重新產生；不能靠手改檔案繞過。
"""
import collections
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT/'src/desktop_app/data'
sys.path.insert(0, str(ROOT/'scripts'))
import known_gaps as subject
import prepare_base_assets as prepare
import redistribution_gates as gates

# A13 決定時的缺口數：8 個 base-wheels 條目共 22 個（A12d 之後）、base-cpython 的 libffi 1 個、
# base-qt 的未知 attribution 84 個加上 opengl32sw.dll 1 個（共 85）。base 總數 108。
EXPECTED_FAMILIES = {'wheels': 22, 'cpython': 1, 'qt': 85}
# B3-9h：候選 X 上 cpu 的 cpu-cpython（libffi 1）與 cpu-wheels（14）已由使用者 2026-12-09 決定接受並揭露，
# 所以已接受的總數為 base 108 加 cpu 15，共 123。
BASE_GAP_TOTAL = 108
CPU_APPROVED_GAPS = {'cpu-cpython': 1, 'cpu-wheels': 14}
# 所有 cpu 條目都回到 open 的狀態：此時揭露 JSON 只含 base 條目，位元組與 A13 固定值相同。
OPEN_BASE_JSON_SHA256 = '933165bf3485e9aea99f7608a64d0f0f4173dca56b9c9bce004e258b9399e3b7'


class KnownGapsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = gates.read_json(subject.DEFAULT_REPORT)
        cls.registry = gates.read_json(gates.REGISTRY)
        cls.text, cls.markdown = subject.render(cls.report, cls.registry)
        cls.cpu = gates.read_json(subject.CPU_REPORT)
        cls.cpu_section = subject.render_cpu(cls.cpu, cls.registry)
        cls.complete_markdown = cls.markdown + '\n' + cls.cpu_section
        cls.accepted = json.loads(cls.text)['accepted_gaps']
        cls.open_registry = cls.open_cpu_registry(cls.registry)
        cls.open_text, _ = subject.render(cls.report, cls.open_registry, cpu_report=cls.cpu)

    @staticmethod
    def open_cpu_registry(registry):
        """回傳 cpu 條目全部退回 open（未決定）的登記表副本，作為「尚未核准」的基準。"""
        open_registry = copy.deepcopy(registry)
        for entry in open_registry['profiles']['cpu']['entries']:
            if entry['status'] == 'user_approved':
                entry.update(status='open', requires_user_decision=True, accepted_gaps=[])
                entry.pop('decision_source', None)
        return open_registry

    def registry_with_cpu_approvals(self):
        registry = copy.deepcopy(self.registry)
        expected = subject.derive(self.cpu, registry)
        decision = Path('docs/history/status/2026-12-09-b3-10a-decisions.md')
        decision_bytes = (ROOT / decision).read_bytes()
        decision_lines = decision_bytes.decode('utf-8').splitlines()
        review_ref = dict(path=subject.CPU_REPORT.relative_to(ROOT).as_posix(),
                          sha256=hashlib.sha256(subject.CPU_REPORT.read_bytes()).hexdigest())
        for number, key in enumerate(('cpu-cpython', 'cpu-wheels'), 1):
            entry = next(entry for entry in registry['profiles']['cpu']['entries'] if entry['id'] == key)
            prefix = f'B3-10a-{number}：{key}）'
            quote, = [line for line in decision_lines if line.startswith('|') and prefix in line]
            entry.update(status='user_approved', requires_user_decision=True, accepted_gaps=expected[key],
                         decision_source=dict(path=decision.as_posix(), sha256=hashlib.sha256(decision_bytes).hexdigest(),
                                              quote=quote))
            if not entry['evidence']:
                entry['evidence'].append(review_ref)
        return registry, expected

    def test_open_cpu_gaps_keep_the_fixed_base_json_bytes(self):
        self.assertFalse(any(key.startswith('cpu-') for key in json.loads(self.open_text)['accepted_gaps']))
        self.assertEqual(hashlib.sha256(self.open_text.encode('utf-8')).hexdigest(), OPEN_BASE_JSON_SHA256)

    def test_approved_cpu_gaps_extend_the_existing_flat_json(self):
        registry, expected = self.registry_with_cpu_approvals()
        text, _ = subject.render(self.report, registry, cpu_report=self.cpu)
        self.assertEqual({key: len(value) for key, value in expected.items()}, CPU_APPROVED_GAPS)
        data = json.loads(text)
        self.assertEqual(data, {'schema_version': 1, 'accepted_gaps': {**json.loads(self.open_text)['accepted_gaps'], **expected}})
        self.assertEqual(list(data['accepted_gaps']), sorted(data['accepted_gaps']))
        self.assertTrue(text.startswith(self.open_text.removesuffix('\n  }\n}\n') + ',\n'))
        self.assertEqual(text, self.text)

    def test_incomplete_or_extra_approved_cpu_gaps_are_rejected(self):
        for omit in (True, False):
            registry, _ = self.registry_with_cpu_approvals()
            entry = next(entry for entry in registry['profiles']['cpu']['entries'] if entry['id'] == 'cpu-wheels')
            if omit:
                entry['accepted_gaps'].pop()
            else:
                entry['accepted_gaps'].append('invented/id')
            with self.subTest(omit=omit):
                with self.assertRaisesRegex(ValueError, 'CPU accepted gaps differ from candidate evidence'):
                    subject.render(self.report, registry, cpu_report=self.cpu)
                with self.assertRaisesRegex(ValueError, 'CPU accepted gaps differ from candidate evidence'):
                    subject.render_cpu(self.cpu, registry)
        registry = copy.deepcopy(self.registry)
        entry = next(entry for entry in registry['profiles']['cpu']['entries'] if entry['id'] == 'cpu-wheels')
        entry['accepted_gaps'] = ['invented/id']
        with self.assertRaisesRegex(ValueError, 'CPU accepted gaps differ from candidate evidence: cpu-wheels'):
            subject.render_cpu(self.cpu, registry)

    def test_cpu_markdown_accepted_rows_match_the_json(self):
        registry, _ = self.registry_with_cpu_approvals()
        text, _ = subject.render(self.report, registry, cpu_report=self.cpu)
        markdown = subject.render_cpu(self.cpu, registry)
        rows = [line.removeprefix('| ').removesuffix(' |').split(' | ') for line in markdown.splitlines()]
        actual = [(cells[0], cells[1]) for cells in rows if len(cells) == 6 and cells[4] == '登記表已接受']
        expected = [(key, gap) for key, values in json.loads(text)['accepted_gaps'].items()
                    if key.startswith('cpu-') for gap in values]
        self.assertCountEqual(actual, expected)
        self.assertIn('登記表已接受只適用於隨包揭露，不代表允許上傳', markdown)

    def v6_inventory_row(self):
        pin = gates.read_json(ROOT / subject.V6_PIN)['files']['inference.onnx']
        return dict(path='_internal/worker-assets/models/ppocrv6-small-rec.onnx', sha256=pin['sha256'], bytes=pin['bytes'])

    def test_model_license_scope_keeps_v4_when_candidate_includes_pinned_v6(self):
        entries = {entry['id']: entry for entry in self.registry['profiles']['cpu']['entries']}
        notices = subject.cpu_notices(ROOT)
        baseline = subject.model_license_rows(self.cpu, entries, notices, ROOT)
        report = copy.deepcopy(self.cpu)
        inventory = report['classification_input']['report']['candidate_inventory']['files']
        row = self.v6_inventory_row()
        inventory.append(row)
        self.assertEqual(subject.model_license_rows(report, entries, notices, ROOT), baseline)
        inventory.append(dict(row, path='other/ppocrv6-small-rec.onnx'))
        with self.assertRaisesRegex(ValueError, 'must cover all candidate ONNX files'):
            subject.model_license_rows(report, entries, notices, ROOT)

    def test_model_license_scope_rejects_v6_at_the_fixed_path_with_wrong_hash_or_size(self):
        entries = {entry['id']: entry for entry in self.registry['profiles']['cpu']['entries']}
        notices = subject.cpu_notices(ROOT)
        row = self.v6_inventory_row()
        for field, value in (('sha256', '0' * 64), ('bytes', row['bytes'] + 1)):
            with self.subTest(field=field):
                report = copy.deepcopy(self.cpu)
                inventory = report['classification_input']['report']['candidate_inventory']['files']
                inventory.append(dict(row, **{field: value}))
                with self.assertRaisesRegex(ValueError, 'CPU candidate PP-OCRv6 ONNX differs from the fixed pin'):
                    subject.model_license_rows(report, entries, notices, ROOT)

    def test_cli_accepts_separate_review_paths_and_the_legacy_profile_option(self):
        with tempfile.TemporaryDirectory() as temporary:
            base, cpu = Path(temporary) / 'base.json', Path(temporary) / 'cpu.json'
            base.write_bytes(subject.DEFAULT_REPORT.read_bytes())
            cpu.write_bytes(subject.CPU_REPORT.read_bytes())
            with patch.object(gates, 'read_json', wraps=gates.read_json) as read_json:
                self.assertEqual(subject.main(['--check', '--base-review', str(base), '--cpu-review', str(cpu)]), 0)
                read_json.assert_any_call(base)
                read_json.assert_any_call(cpu)
            self.assertEqual(subject.main(['--check', '--profile', 'cpu', '--source-review', str(cpu)]), 0)
            with self.assertRaises(SystemExit) as error:
                subject.main(['--check', '--profile', 'cpu', '--source-review', str(cpu), '--cpu-review', str(cpu)])
            self.assertEqual(error.exception.code, 2)

    def test_committed_files_match_the_catalog_derivation(self):
        self.assertEqual(subject.JSON_PATH.read_text(encoding='utf-8'), self.text)
        self.assertEqual(subject.MARKDOWN_PATH.read_text(encoding='utf-8'), self.complete_markdown)
        self.assertEqual(subject.main(['--check']), 0)

    def test_check_fails_when_the_disclosure_is_stale_or_missing(self):
        stale = json.loads(self.text)
        stale['accepted_gaps']['base-qt'] = stale['accepted_gaps']['base-qt'][1:]
        with tempfile.TemporaryDirectory() as temporary:
            json_copy, md_copy = Path(temporary)/'known-gaps.json', Path(temporary)/'known-gaps.md'
            json_copy.write_text(json.dumps(stale), encoding='utf-8')
            md_copy.write_text(self.complete_markdown, encoding='utf-8')
            with patch.object(subject, 'JSON_PATH', json_copy), patch.object(subject, 'MARKDOWN_PATH', md_copy):
                self.assertEqual(subject.main(['--check']), 1)
            with patch.object(subject, 'JSON_PATH', Path(temporary)/'absent.json'), \
                    patch.object(subject, 'MARKDOWN_PATH', md_copy):
                self.assertEqual(subject.main(['--check']), 1)

    def test_cpu_disclosure_lists_inventory_supplements_and_distinguishes_open_gaps(self):
        for file in ('opencv-zlib', 'opencv-libpng', 'opencv-ittapi-bsd3', 'libaom-PATENTS',
                     'dav1d', 'raqm', 'clipper-header', 'bsl-1.0', 'libyaml',
                     'paddleocr', 'rapidocr-onnxruntime'):
            self.assertIn(f'| supplemental/{file}.txt |', self.cpu_section)
        for item in ('OpenCV Orbbec', '2021 Update 10', '2026.0.0', 'numpy/gcc-runtime-libgfortran',
                     'onnxruntime/onnxruntime-third-party-superset', 'pillow/fribidi', 'pillow/libyuv'):
            self.assertIn(item, self.cpu_section)
        self.assertIn('待確認', self.cpu_section)
        # B3-9h：cpu-cpython 與 cpu-wheels 已登記接受，其餘條目仍待確認。
        self.assertIn('| 登記表已接受 |', self.cpu_section)
        for observation in ('已在 hosted Windows 觀測', 'Orbbec: YES', '未觀測到獨立 Orbbec 模組',
                            '未接硬體', '不能排除靜態併入'):
            self.assertIn(observation, self.cpu_section)

    def test_cpu_check_rejects_a_missing_supplemental_notice_row(self):
        lines = self.complete_markdown.splitlines(keepends=True)
        notice_cell = '| supplemental/libyaml.txt |'
        remaining = [line for line in lines if notice_cell not in line]
        self.assertEqual(len(lines) - len(remaining), 1)
        with tempfile.TemporaryDirectory() as temporary:
            md_copy = Path(temporary)/'known-gaps.md'
            md_copy.write_text(''.join(remaining), encoding='utf-8')
            with patch.object(subject, 'MARKDOWN_PATH', md_copy):
                self.assertEqual(subject.main(['--profile', 'cpu', '--check']), 1)

    def test_cpu_check_rejects_a_missing_model_or_omitted_license_reason(self):
        self.assertEqual(subject.main(['--profile', 'cpu', '--check']), 0)
        model_rows = [row for row in self.cpu_section.splitlines() if row.startswith('| ch_') and '.onnx |' in row]
        self.assertEqual(len(model_rows), 3)
        for row in model_rows:
            name, _, _, status, reason = row.removeprefix('| ').removesuffix(' |').split(' | ')
            self.assertEqual(status, '轉檔授權未逐檔確認')
            self.assertTrue(reason)
            with tempfile.TemporaryDirectory() as temporary:
                md_copy = Path(temporary)/'known-gaps.md'
                with patch.object(subject, 'MARKDOWN_PATH', md_copy):
                    for invalid in ('', row.replace(status, ''), row.replace(reason, '')):
                        with self.subTest(model=name, missing=not invalid):
                            md_copy.write_text(self.complete_markdown.replace(row, invalid), encoding='utf-8')
                            self.assertEqual(subject.main(['--profile', 'cpu', '--check']), 1)

    def test_cpu_model_evidence_cannot_drop_a_candidate_member_or_license_scope(self):
        entries = {entry['id']: entry for entry in self.registry['profiles']['cpu']['entries']}
        evidence = gates.read_json(ROOT/subject.MODEL_SOURCE)
        incomplete = copy.deepcopy(evidence)
        incomplete['members'].pop()
        missing_scope = copy.deepcopy(evidence)
        del missing_scope['members'][-1]['license_scope']
        changed_model = copy.deepcopy(evidence)
        changed_model['members'][-1]['sha256'] = '0'*64
        notices = subject.cpu_notices(ROOT)
        real_read_json = gates.read_json
        model_path = ROOT/subject.MODEL_SOURCE
        # 只替換模型證據檔，其餘檔案（例如 v6 pin）仍讀真實內容。
        def read_with_model(path, *args, **kwargs):
            return report if Path(path) == model_path else real_read_json(path, *args, **kwargs)
        for report, error in ((incomplete, 'cover all'), (missing_scope, 'Missing model license status or reason'),
                              (changed_model, 'matching hashes')):
            with self.subTest(error=error), patch.object(gates, 'read_json', side_effect=read_with_model):
                with self.assertRaisesRegex(ValueError, error):
                    subject.model_license_rows(self.cpu, entries, notices, ROOT)

    def test_v6_disclosure_rows_equal_the_pin_values(self):
        # B3-6c2：v6 列由 pin 推導，揭露中的大小、SHA-256 與 revision 必須逐項等於 pin。
        pin = gates.read_json(ROOT/subject.V6_PIN)
        rows, fields = subject.v6_disclosure_rows(pin, ROOT)
        expected = [(fields['files.inference.onnx.bytes'], fields['files.inference.onnx.sha256']),
                    (fields['keys.bytes'], fields['keys.sha256']),
                    (fields['files.inference.yml.bytes'], fields['files.inference.yml.sha256']),
                    (fields['license.bytes'], fields['license.sha256']),
                    (fields['note.bytes'], fields['note.sha256'])]
        self.assertEqual([(size, digest) for _, _, size, digest in rows], expected)
        self.assertEqual(fields['source.revision'], pin['source']['revision'])
        self.assertIn('revision `'+pin['source']['revision']+'`', self.cpu_section)
        for _, _, size, digest in rows:
            self.assertIn(f'| {size} | {digest} |', self.cpu_section)

    def test_v6_pin_tampering_or_missing_field_fails_generation(self):
        pin = gates.read_json(ROOT/subject.V6_PIN)
        tampered_onnx = copy.deepcopy(pin)
        tampered_onnx['files']['inference.onnx']['sha256'] = '0'*64
        tampered_revision = copy.deepcopy(pin)
        tampered_revision['source']['revision'] = 'a'*40
        tampered_note = copy.deepcopy(pin)
        tampered_note['note']['sha256'] = '1'*64
        tampered_license = copy.deepcopy(pin)
        tampered_license['license']['bytes'] += 1
        missing_keys = copy.deepcopy(pin)
        del missing_keys['keys']['lines']
        missing_note = copy.deepcopy(pin)
        del missing_note['note']
        cases = ((tampered_onnx, 'PP-OCRv6 ONNX differs from the official check'),
                 (tampered_revision, 'PP-OCRv6 pin revision differs'),
                 (tampered_note, 'PP-OCRv6 pin differs from the file: MODEL-NOTICE'),
                 (tampered_license, 'PP-OCRv6 pin differs from the file: PaddleOCR-LICENSE'),
                 (missing_keys, 'PP-OCRv6 pin missing field: keys.lines'),
                 (missing_note, 'PP-OCRv6 pin missing field: note.bytes'))
        for changed, error in cases:
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                subject.v6_disclosure(changed, ROOT)

    def test_v6_open_items_stay_pending_and_are_not_claimed_as_confirmed(self):
        v6_start = self.cpu_section.index('### PP-OCRv6 small 識別模型（B3-6c2）')
        v6 = self.cpu_section[v6_start:]
        for item in ('LICENSE 連結現況', '逐檔授權', '轉檔授權', '字表授權範圍'):
            self.assertIn(f'| {item} | 待確認 |', v6)
        self.assertIn('僅限受管 CPU ZIP 揭露', v6)
        self.assertNotRegex(v6, r'已確認|已核對授權')

    def test_gap_counts_match_the_a13_inventory(self):
        base = {k: v for k, v in self.accepted.items() if k.startswith('base-')}
        self.assertEqual(sum(len(v) for k, v in base.items() if k.startswith('base-wheels-')),
                         EXPECTED_FAMILIES['wheels'])
        self.assertEqual(base['base-cpython'], ['cpython/libffi'])
        self.assertEqual(len(base['base-qt']), EXPECTED_FAMILIES['qt'])
        self.assertEqual(len(base), 10)
        self.assertEqual(sum(len(v) for v in base.values()), BASE_GAP_TOTAL)
        cpu = {k: v for k, v in self.accepted.items() if k.startswith('cpu-')}
        self.assertEqual({k: len(v) for k, v in cpu.items()}, CPU_APPROVED_GAPS)
        self.assertEqual(sum(len(v) for v in self.accepted.values()), BASE_GAP_TOTAL + sum(CPU_APPROVED_GAPS.values()))

    def test_disclosure_shape_matches_the_gate_contract(self):
        data = json.loads(self.text)
        self.assertEqual(set(data), {'schema_version', 'accepted_gaps'})
        self.assertIs(type(data['schema_version']), int)
        self.assertEqual(data['schema_version'], 1)
        known_ids = {entry['id'] for profile in self.registry['profiles'].values() for entry in profile['entries']}
        self.assertTrue(set(data['accepted_gaps']) <= known_ids)
        for key, values in data['accepted_gaps'].items():
            self.assertRegex(key, r'^[a-z0-9-]+$')
            gates.validate_gap_ids(values)
            self.assertEqual(values, sorted(values))
            self.assertEqual(len(values), len(set(values)))

    def test_every_gap_has_a_human_description_and_the_table_is_complete(self):
        # cpu 的登記表已接受列在 CPU 節，所以比對完整的揭露 Markdown（基本包表＋CPU 節）。
        for values in self.accepted.values():
            for gap in values:
                self.assertIn('| '+gap+' |', self.complete_markdown)
        self.assertIn(f'共 {BASE_GAP_TOTAL} 項。', self.markdown)

    def test_derivation_follows_the_source_review(self):
        # 候選中 libffi 若已有執行期觀測，就不再是缺口；推導結果必須跟著變，不能沿用舊清單。
        changed = copy.deepcopy(self.report)
        for row in changed['classification_input']['report']['cpython_components']['files']:
            if row['component'] == 'libffi':
                row['observed_version'] = row['declared_version']
                row['version_status'] = 'runtime-observed'
        accepted = subject.derive(changed, self.registry)
        self.assertNotIn('base-cpython', accepted)
        base_accepted = {k: v for k, v in self.accepted.items() if k.startswith('base-')}
        self.assertEqual(subject.derive(self.report, self.registry), base_accepted)

    def test_limitations_text_keeps_every_a13_6_item(self):
        text = (DATA/'licenses'/prepare.LIMITATIONS_MD).read_text(encoding='utf-8')
        # B3-6c1：受管 CPU 限制改為核准句；舊的「繁體中文準確度有已知缺口」句不得再出現。
        for phrase in ['測試版非正式版', '選配 CPU OCR 已改用 PP-OCRv6 small', '固定繁中、簡中、英文合成樣本通過',
                       '真實掃描驗證有限（簡中僅以公開範例驗證，不等於您自己的簡中文件）', '結果請核對', '內建 Tesseract 不受影響', 'RAM 為軟性預算',
                       '未在乾淨 Windows 10／11 實機完整驗收', 'GPU 未在實卡驗證', 'known-gaps.json',
                       '安裝程式與 tesseract.exe 無程式碼簽章', 'GitHub Issues']:
            self.assertIn(phrase, text)
        self.assertNotIn('繁體中文準確度有已知缺口', text)

    def test_disclosure_files_exist_and_are_linked_from_the_guide(self):
        for name in prepare.DISCLOSURE_FILES:
            self.assertTrue((DATA/'licenses'/name).is_file(), name)
        joined = '\n'.join(prepare.base_guide('0.0.0', [dict(name='x', version='1')], False))
        self.assertIn(prepare.KNOWN_GAPS_MD, joined)
        self.assertIn(prepare.KNOWN_GAPS_JSON, joined)
        self.assertIn(prepare.LIMITATIONS_MD, joined)


if __name__ == '__main__':
    unittest.main()
