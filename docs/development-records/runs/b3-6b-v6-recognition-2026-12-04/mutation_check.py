"""B3-6b 突變測試：每次只改一處，跑相關測試模組，確認失敗後還原並核對雜湊。"""
import hashlib
import os
from pathlib import Path
import subprocess
import sys

WT = Path('/home/user/MarkItDown-exe/.claude/worktrees/agent-a5d083178cdd2158b')
S = Path('/tmp/claude-0/-home-user-MarkItDown-exe/4c4fa8db-71d4-5f78-b162-4bc8918c39ae/scratchpad')
PY = str(S / 'venv/bin/python')
ENV = {**os.environ, 'PYTHONPATH': 'src:tests', 'QT_QPA_PLATFORM': 'offscreen',
       'OMP_NUM_THREADS': '1', 'XDG_RUNTIME_DIR': str(S / 'xdg'), 'TESSDATA_PREFIX': str(S / 'tessdata')}
ENV.pop('MARKITDOWN_OCR_V6_DIR', None)
ENV.pop('CI', None)

MUTATIONS = [
    ('M1 hash comparison removed (onnx_ocr.verify_v6_files)',
     'src/desktop_app/onnx_ocr.py',
     'if sha != expected_sha:', 'if False:'),
    ('M2 keys path not passed to RapidOCR (onnx_ocr._create)',
     'src/desktop_app/onnx_ocr.py',
     'options.update(rec_model_path=str(self.recognizer.onnx), rec_keys_path=str(self.recognizer.keys))',
     'options.update(rec_model_path=str(self.recognizer.onnx))'),
    ('M3 CTC class check disabled (onnx_ocr.check_ctc_classes)',
     'src/desktop_app/onnx_ocr.py',
     'if type(classes) is not int or classes != V6_CTC_CLASSES or characters != V6_CTC_CLASSES:',
     'if False:'),
    ('M4 frozen worker honors environment variable (server.ocr_recognizer)',
     'src/desktop_app/component_workers/server.py',
     "root = Path(sys._MEIPASS)/'worker-assets'/'models'",
     "root = Path(os.environ.get(V6_DIRECTORY_ENV) or sys._MEIPASS)/'worker-assets'/'models'"),
    ('M5 unfrozen without directory falls back silently (server.ocr_recognizer)',
     'src/desktop_app/component_workers/server.py',
     "wire.require(bool(raw), '非凍結執行需設定 MARKITDOWN_OCR_V6_DIR，不退回 v4。')",
     "pass"),
    ('M6 v4 rec still verified under v6 (onnx_ocr.verify_models)',
     'src/desktop_app/onnx_ocr.py',
     'if recognizer is not None and name == V4_REC_NAME:', 'if False:'),
]

TEST_MODULES = ['test_onnx_ocr', 'test_ocr_v6_worker']


def run_tests():
    done = subprocess.run([PY, '-m', 'unittest', *TEST_MODULES], cwd=WT, env=ENV,
                          capture_output=True, text=True, timeout=900)
    tail = (done.stderr or '').strip().splitlines()[-1:] or ['']
    return done.returncode, tail[0]


def main():
    results = []
    for label, rel, old, new in MUTATIONS:
        path = WT / rel
        original = path.read_bytes()
        before = hashlib.sha256(original).hexdigest()
        text = original.decode('utf-8')
        count = text.count(old)
        if count != 1:
            results.append((label, f'SKIP: pattern count {count}', None))
            continue
        try:
            path.write_bytes(text.replace(old, new, 1).encode('utf-8'))
            code, summary = run_tests()
        finally:
            path.write_bytes(original)
        after = hashlib.sha256(path.read_bytes()).hexdigest()
        results.append((label, f'exit={code} {summary}', before == after))
    for label, outcome, restored in results:
        print(label, '|', outcome, '| restored_identical=' + str(restored))
    # 基準：未突變時必須全數通過（不含 skip 的 v6 真實辨識）。
    code, summary = run_tests()
    print('BASELINE |', f'exit={code} {summary}')


if __name__ == '__main__':
    main()
