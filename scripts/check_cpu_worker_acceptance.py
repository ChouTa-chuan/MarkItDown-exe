"""C07 真正 frozen 元件驗收：控制端不得安裝 OCR runtime，金鑰只存在記憶體。

B3-6b 新增（真正的 frozen worker 上執行）：
- 三張固定合成圖（繁中、簡中、英文）逐一辨識，斷言文字目標。這些圖與 b3b 證據相同，雜湊記於 tests/fixtures。
- 已安裝的 PP-OCRv6 ONNX 或字表任改一個 byte 後，辨識必須被拒；還原後必須再次成功，證明失敗確實來自改檔。
- fixed_samples_passed 只代表固定樣本通過，不代表真實掃描品質；traditional_chinese_quality_passed 仍為 False。
"""
import argparse
import base64
from datetime import datetime, timedelta, timezone
import hashlib
from importlib import metadata, resources, util
import json
import os
from pathlib import Path
import platform
import re
import tempfile
from threading import Event
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from desktop_app.capabilities import HostContext
from desktop_app.component_workers.binding import CPUWorkerBinding
from desktop_app.components.catalog import CatalogVerifier, TrustPolicy, canonical_json
from desktop_app.components.contracts import ComponentSpec, Version
from desktop_app.components.downloads import DownloadService
from desktop_app.components.lifecycle import ComponentManager
from desktop_app.components.registry import ComponentRegistry, IntegrityError
from desktop_app.core import State
from desktop_app.onnx_ocr import V6_KEYS_NAME, V6_ONNX_NAME
from desktop_app.resources import MIB, Policy
from cpu_fixture_diagnostics import FixtureStderr
from cpu_lifecycle_acceptance import acceptance as lifecycle_acceptance

ROOT = Path(__file__).resolve().parents[1]
# 三張固定合成圖與判定目標（去除空白後比對）；與 tests/test_onnx_ocr.py 的斷言一致。
FIXED_SAMPLES = (
    ('traditional', 'ocr-traditional-meeting.png', ('繁體中文', '會議紀錄')),
    ('simplified', 'ocr-simplified-meeting.png', ('简体中文', '会议记录')),
    ('english', 'ocr-english-document.png', ('DOCUMENTSCANTEST', 'Invoicetotal12345')),
)


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def environment():
    """只列套件版本及可用性，不讀環境機密或使用者資料。"""
    return dict(packages={item.metadata['Name']: item.version for item in metadata.distributions()},
                native_available={name: util.find_spec(name) is not None
                                  for name in ('onnxruntime', 'rapidocr_onnxruntime', 'numpy', 'PIL', 'PySide6')})


def acceptance(package_directory, report_path, geos_replacements=None):
    before = environment()
    require(not any(before['native_available'].values()), '控制端不得預先安裝原生 OCR／Qt 套件。')
    spec = ComponentSpec.from_dict(json.loads((package_directory/'component.json').read_bytes()))
    now = datetime.now(timezone.utc)
    stamp = lambda value: value.strftime('%Y-%m-%dT%H:%M:%SZ')
    key = Ed25519PrivateKey.generate()
    policy = TrustPolicy(1, 'c07-development', 1, {'ephemeral': key.public_key().public_bytes_raw()},
                         frozenset(), ('https://example.invalid',))
    payload = dict(schema_version=1, catalog_id='c07-development', revision=1, trust_policy_version=1,
                   issued_at=stamp(now-timedelta(minutes=1)), expires_at=stamp(now+timedelta(hours=1)),
                   components=[spec.to_dict()])
    envelope = canonical_json(dict(payload=payload, signature=dict(algorithm='ed25519', key_id='ephemeral',
                              value=base64.b64encode(key.sign(canonical_json(payload))).decode())))
    verifier = CatalogVerifier(policy)
    events = []
    health_observations = []
    with tempfile.TemporaryDirectory(prefix='markitdown-c07-acceptance-') as temporary:
        root = Path(temporary)/'中文受管環境'
        registry = ComponentRegistry(root/'state')
        binding = CPUWorkerBinding(root/'state/.locks/worker-use.lock', Policy(budget=2048*MIB, reserve=0),
            notify=lambda state,message:events.append(dict(state=state.value,message=message)),
            data_directory=root if geos_replacements is not None else None)

        def actual_health(component, directory, host):
            # 只對固定公開health fixture的真正子程序保存stderr，不改產品的診斷隱私契約或執行結果。
            import subprocess
            original=subprocess.Popen
            report_path.parent.mkdir(parents=True,exist_ok=True)
            stderr_path=report_path.parent/('health-'+str(len(health_observations))+'.stderr.log')
            stdout_path=report_path.parent/('health-'+str(len(health_observations))+'.stdout.log')

            def observed(*args,**kwargs):
                kwargs={**kwargs,'env':{**kwargs.get('env',os.environ),'MARKITDOWN_FIXED_HEALTH_TRACE':'1'}}
                process=original(*args,**kwargs)
                process.stderr=FixtureStderr(process.stderr,stderr_path)
                process.stdout=FixtureStderr(process.stdout,stdout_path)
                return process
            with patch('desktop_app.component_workers.client.subprocess.Popen',side_effect=observed):
                result = binding.health(component, directory, host)
            health_observations.append(dict(staging=directory.is_relative_to(root/'state/lifecycle-staging'),
                                            passed=result.passed, message=result.detail))
            (report_path.parent/'health-observations.json').write_text(json.dumps(health_observations,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            if not result.passed:
                detail=stderr_path.read_bytes().decode('utf-8',errors='replace') if stderr_path.exists() else ''
                detail=re.sub(r'File "[^"\n]*[\\/]([^"\\/]+)"',r'File "\1"',detail)[-900:]
                raise RuntimeError('Fixed-fixture health failed: '+result.detail+'; events='+str(events[-3:])+'; stderr='+detail)
            return result

        host = HostContext(platform.system().lower(), 'x86_64', Version.parse(metadata.version('markitdown-desktop')),
                           Version.parse('1.0.0'))
        manager = ComponentManager(registry, verifier, host, {'onnx.cpu.health': actual_health}, reserve_bytes=0)
        download = DownloadService(root/'cache', verifier, registry, reserve_bytes=0)
        cached = download.import_offline(envelope, *spec.key, package_directory/'onnx-cpu-ocr-development.zip')
        # PATH 留空，仍沿用 proxy／CA；實際 CPU 推論只能使用獨立包內 runtime。
        with patch.dict(os.environ, {'PATH': ''}):
            installed = manager.install(envelope, *spec.key, cached.path)
            require(installed.state == 'ready', '實際元件安裝失敗。')
            source = Path(resources.files('desktop_app').joinpath('data', 'worker-health.png'))
            destination = root/'English CPU.md'
            result = binding.run_managed(manager, envelope, source, destination,
                                         notify=lambda state, message: events.append(dict(state=state.value, message=message)))
            require(result.state == State.COMPLETED, result.message)
            require(result.pid != os.getpid() and result.report['runtime']['frozen'], '未使用真正獨立 frozen worker。')
            require(result.report['providers'] == ['CPUExecutionProvider']*3, '實際 provider 不是 CPU。')
            expected = json.loads(Path(resources.files('desktop_app').joinpath('data', 'worker-health.json')).read_bytes())['expected']
            require(expected in ' '.join(result.report['text'].split()), '英文辨識未達固定功能目標。')

            # B3-6b：三張固定合成圖在真正 frozen worker 上辨識（繁、簡、英），斷言目標文字。
            samples = {}
            for label, name, targets in FIXED_SAMPLES:
                image = ROOT/'tests/fixtures'/name
                sample = binding.run_managed(manager, envelope, image, root/('sample-'+label+'.md'))
                require(sample.state == State.COMPLETED, '固定樣本辨識失敗：'+label+'；'+str(sample.message))
                compact = ''.join(sample.report['text'].split())
                require(all(target in compact for target in targets), '固定樣本未達目標文字：'+label)
                samples[label] = dict(passed=True, output_sha256=hashlib.sha256(sample.report['text'].encode('utf-8')).hexdigest())

            bad = root/'invalid.png'
            bad.write_bytes(b'invalid image')
            bad_destination = root/'invalid.md'
            failed = binding.run_managed(manager, envelope, bad, bad_destination)
            require(failed.state == State.FAILED and not bad_destination.exists(), '無效影像未隔離。')
            next_result = binding.run_managed(manager, envelope, source, root/'after failure.md')
            require(next_result.state == State.COMPLETED, '前次引擎失敗污染後續工作。')
            cancel = Event()
            cancelled = binding.run_managed(manager, envelope, source, root/'cancelled.md', cancel=cancel,
                          notify=lambda state, message: cancel.set() if message.endswith('loading') else None)
            require(cancelled.state == State.CANCELLED and not (root/'cancelled.md').exists(), '原生程序取消／輸出保護失敗。')
            low = CPUWorkerBinding(manager.worker_guard_path, Policy(budget=MIB, reserve=0))
            runner = low.runner(spec, registry.installation_path(spec))
            runner.resource_wait = 0.1
            insufficient = runner.run(operation='health')
            require(insufficient.state == State.FAILED and insufficient.pid is None, 'RAM 不足時仍啟動引擎。')

            # B3-6b：已安裝的 v6 字表與 ONNX 各改一個 byte，辨識必須被拒；還原後必須恢復成功。
            models = registry.installation_path(spec)/'_internal/worker-assets/models'
            tamper_results = {}
            for name in (V6_KEYS_NAME, V6_ONNX_NAME):
                target = models/name
                original_bytes = target.read_bytes()
                changed = bytearray(original_bytes)
                changed[len(changed)//2] ^= 0x01
                tampered_output = root/('tampered-'+name+'.md')
                try:
                    target.write_bytes(bytes(changed))
                    # 受管驗證在啟動 worker 前（lease → verify_tree）就丟 IntegrityError，
                    # 不一定包成 FAILED 結果；兩種形式都算「被拒」，其他例外仍視為驗收失敗。
                    try:
                        rejected = binding.run_managed(manager, envelope, source, tampered_output)
                        refused = rejected.state == State.FAILED
                    except IntegrityError:
                        refused = True
                    require(refused and not tampered_output.exists(), '改檔後的 v6 資產仍被接受：'+name)
                finally:
                    target.write_bytes(original_bytes)
                restored = binding.run_managed(manager, envelope, source, root/('restored-'+name+'.md'))
                require(restored.state == State.COMPLETED, '還原後無法辨識，改檔測試未乾淨復原：'+name)
                tamper_results[name] = dict(rejected=True, restored=True)

        original_manifest = registry.installation_path(spec)/'_internal/worker-assets/installed-manifest.json'
        native_manifest = registry.installation_path(spec)/'_internal/worker-assets/native/manifest.json'
        originals = json.loads(original_manifest.read_bytes())
        natives = json.loads(native_manifest.read_bytes())
        result_report = result.report
        output = destination.read_bytes()
        if platform.system()=='Windows':
            # 真正frozen程式在父管道EOF時須退出72；不得留下持有共享鎖的孤兒。
            import subprocess
            from desktop_app.components.locks import file_lock
            from desktop_app.component_workers import protocol as wire
            probe=root/'parent-eof'
            probe.mkdir()
            executable=registry.installation_path(spec)/'MarkItDownOCRWorker.exe'
            orphan=subprocess.run([str(executable),'--job-directory',str(probe),'--guard',str(manager.worker_guard_path)],
                input=b'',capture_output=True,timeout=20,env={**os.environ,'PATH':''})
            require(orphan.returncode==72,'Frozen worker did not exit on parent EOF: '+str(orphan.returncode))
            hello=wire.event(wire.decode(orphan.stdout))
            require(hello['type']=='hello' and hello['frozen'],'EOF probe did not use the real frozen worker')
            with file_lock(manager.worker_guard_path,exclusive=True):
                pass
        with patch.dict(os.environ, {'PATH': ''}):
            lifecycle=lifecycle_acceptance(manager,envelope,spec,cached.path,root,report_path.parent/'cpu-lifecycle.json')
        geos = None
        if geos_replacements is not None:
            from check_geos_worker import verify_replacements
            # 損壞替換檔是預期反例，不經一般驗收的 stderr 包裝器重拋 RuntimeError。
            # 用產品的健康回呼驗證介面實際看見的失敗原因。
            with patch.dict(os.environ, {'PATH': ''}), patch.dict(
                manager.health_checks, {'onnx.cpu.health': binding.health}
            ):
                geos = verify_replacements(manager, binding, envelope, spec, source, root, geos_replacements, result)
        manager.remove(*spec.key)
        require(not registry.installation_path(spec).exists(), '閒置元件移除未完成。')
    after = environment()
    require(before == after, '安裝或推論改動主控制端 Python 套件。')
    require(all(item['passed'] for item in health_observations) and len(health_observations) >= 2,
            '沒有 staging 與正式位置的實際 OCR 健康檢查。')
    require(any(item['staging'] for item in health_observations) and any(not item['staging'] for item in health_observations),
            '健康檢查位置不完整。')
    report_path.parent.mkdir(parents=True, exist_ok=True)
    (report_path.parent/'frozen-english-output.md').write_bytes(output)
    (report_path.parent/'frozen-worker-result.json').write_text(json.dumps(result_report, ensure_ascii=False, indent=2)+'\n')
    base_checks = ['signed offline import', 'staging real CPU health', 'final real CPU health',
                   'managed real OCR lease', 'invalid PNG failure isolated', 'subsequent real OCR succeeds',
                   'cancel native worker without output', 'RAM rejection before spawn',
                   'frozen fixed traditional, simplified and English samples recognized',
                   'installed v6 keys and ONNX byte tamper rejected and restored',
                   'remove idle real bundle', 'controller package environment unchanged']
    windows_checks = ['frozen parent EOF exits72 and releases native worker guard']
    checks = base_checks + (windows_checks if platform.system()=='Windows' else [])
    report = dict(recorded_at=now.isoformat(), source_version=metadata.version('markitdown-desktop'), accepted=True,
                  platform=platform.platform(), controller=before, controller_unchanged=before == after,
                  path_empty_during_install_health_and_inference=True, ephemeral_test_key_not_saved=True,
                  package_sha256=spec.package_sha256, package_bytes=spec.download_bytes,
                  unpacked_bytes=spec.unpacked_bytes, files=len(spec.files), health_checks=health_observations,
                  actual_worker_pid=result.pid, actual_providers=result_report['providers'], runtime=result_report['runtime'],
                  checks=checks, checks_passed=len(checks), events=events,
                  output_sha256=hashlib.sha256(output).hexdigest(),
                  fixed_samples=samples, fixed_samples_passed=True, tamper_checks=tamper_results,
                  installed_notice_packages=len(originals['packages']), installed_notice_files=len(originals['files']),
                  native_binary_records=len(natives['files']), native_copyright_packages=len(natives['native_copyrights']),
                  windows_executed=(platform.system()=='Windows'), gpu_executed=False,
                  # 固定樣本通過不等於真實繁中掃描品質；此旗標維持 False，由證據 README 說明。
                  traditional_chinese_quality_passed=False, production_release=False)
    report['lifecycle'] = lifecycle
    if geos is not None:
        report['geos_replacement'] = geos
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps(dict(accepted=True, checks=report['checks_passed'], frozen=True, controller_native_packages=False), ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--package-directory', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--geos-replacements', type=Path)
    args = parser.parse_args()
    acceptance(args.package_directory, args.report, args.geos_replacements)
