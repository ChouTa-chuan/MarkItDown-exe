# A13b 稽核回歸基準

在專案根目錄執行下列指令，將報告標準輸出的 JSON 轉成固定摘要。

```sh
python scripts/candidate_binding_audit.py --report-only tests/fixtures/candidate-binding/a13b-manifest.json |
  python -c 'import hashlib,json,sys; r=json.load(sys.stdin); b=json.dumps(r,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode(); print(json.dumps({"rows":len(r["rows"]),"report_sha256":hashlib.sha256(b).hexdigest()},indent=2))' > tests/fixtures/candidate-binding/a13b-results.json
```

報告使用目前工作樹的 `packaging/redistribution/obligations.json`，所以 B3-9h 將義務重綁到 X 時，須一併更新清單與測試基準。原有 B3-9c 回歸只驗 A13b 各列及結果指紋的穩定性。B3-9h 應以 X 要求必須核對的列全數通過。
