"""B3-9c：合成證據及 A13b 歷史差異皆可重跑，不使用產品或真實使用者文件。"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import candidate_binding_audit as audit

X = '1' * 40
SHA = '2' * 64
NATIVE = 'native.dll'
BUNDLE = '_internal/desktop_app/data/licenses/known-gaps.json'
LICENSE = 'src/desktop_app/data/licenses/known-gaps.json'
ROW = '_internal/native.dll'
OBS = 'evidence/windows-observation.json'
ORIGIN = 'evidence/origin-known-review.json'
CAT = 'packaging/embedded/base-windows.json'
ARCHIVE = 'docs/history/status/2026-12-08-approval.md'


class CandidateBindingAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = X
        self.license = self.write(LICENSE, '{}')
        self.origin = self.write(ORIGIN, {'rows':[{'path':ROW,'sha256':SHA}]})
        self.obs = self.write(OBS, {'check':'cpu-native-observation','records':{
            'example':{'binaries':{NATIVE:SHA}}}})
        self.archive = self.write(ARCHIVE, '固定決定\n')
        self.refs = {}
        self.make_reviews()
        self.cat = self.write(CAT, {'profile':'base','source_commit':X,'source_review':self.refs['base']})
        self.entries = {
            'base': [
                {'id':'base-binding','status':'evidence_complete',
                 'evidence':[self.refs['base'],self.license,self.origin,self.obs,self.cat],
                 'decision_source':{**self.archive,'quote':'範例'}},
                {'id':'base-open', 'status':'open','evidence':[self.write('evidence/open.txt','示例')]},
            ],
            'cpu': [{'id':'cpu-binding','status':'evidence_complete','evidence':[self.refs['cpu']]}],
        }
        self.update_registry()
        es,_,_,_ = audit.enumerate_evidence(self.root)
        self.manifest = dict(schema_version=1,source_commit=X,reviews=self.refs,rows=[])
        by_path = {
            self.license['path']:{'rule':'bundled','bundle_path':BUNDLE},
            self.origin['path']: {'rule':'row-hashes'}, self.obs['path']:{'rule':'native-sha'},
            self.cat['path']:{'rule':'catalog-source'}, self.archive['path']:{'rule':'decision-archive'},
        }
        for e in es:
            if e.blocking:
                self.manifest['rows'].append(
                    {k:getattr(e,k) for k in ('profile','owner','location','path','sha256')}
                    | by_path.get(e.path,{'rule':'candidate-review'}))

    def write(self,name,value):
        p = self.root / name
        p.parent.mkdir(parents=True,exist_ok=True)
        data = (value if isinstance(value,str) else json.dumps(value,ensure_ascii=False)).encode()
        p.write_bytes(data)
        return dict(path=name,sha256=hashlib.sha256(data).hexdigest())

    def make_reviews(self, *, review_source=X, add_disclosure=True, pin=True, event='workflow_dispatch', attachments=()):
        for profile in ('base','cpu'):
            inventory = [{'path':ROW,'sha256':SHA}]
            if profile=='base' and add_disclosure:
                inventory.append({'path':BUNDLE,'sha256':self.license['sha256']})
            if profile == 'cpu':
                inventory.extend(attachments)
            raw = dict(profile=profile,source_commit=review_source,
                       native_files=[{'file':NATIVE,'bundled_sha256':SHA}],
                       candidate_inventory={'files':inventory})
            payload = dict(check='candidate-source-review',schema_version=1,accepted=True,profile=profile,
                           selection=dict(source_commit=review_source,explicitly_pinned=pin,event=event),
                           classification_input={'report':raw},
                           classification={'files':[dict(path=ROW,sha256=SHA,status='origin-known')]})
            self.refs[profile] = self.write(f'evidence/{profile}-source-review.json',payload)

    def update_registry(self):
        self.write(audit.REGISTRY,dict(schema_version=3,profiles={p:dict(source_commit=self.source,entries=e)
                                                                for p,e in self.entries.items()}))

    def rebind(self,old,new):
        for es in self.entries.values():
            for e in es:
                e['evidence'] = [new if r['path']==old['path'] else r for r in e['evidence']]
        self.update_registry()
        for row in self.manifest['rows']:
            if row['path']==old['path']:
                row.update(new)

    def assert_blocked(self, reason, *, owner=None):
        r = audit.audit(self.root,self.manifest)
        self.assertFalse(r['accepted'])
        self.assertTrue(any(row['status']==audit.FAIL and row['reason']==reason
                            and row['blocking'] and (owner is None or row['owner']==owner)
                            for row in r['rows']),r)

    def test_synthetic_positive_and_open_entries(self):
        r = audit.audit(self.root,self.manifest)
        self.assertTrue(r['accepted'])
        self.assertTrue(r['completed'])
        self.assertTrue(any(x['status']==audit.SKIP and not x['blocking'] for x in r['rows']))

    def test_old_source_review_rejected_even_if_hash_is_current(self):
        old = self.refs.copy()
        self.make_reviews(review_source='3'*40)
        for p in old:
            self.rebind(old[p],self.refs[p])
        self.assert_blocked(audit.BAD_REVIEW,owner='候選審閱')

    def test_unpinned_or_wrong_event_rejected(self):
        for pin,event in ((False,'workflow_dispatch'),(True,'pull_request')):
            with self.subTest(pin=pin,event=event):
                old = self.refs.copy()
                self.make_reviews(pin=pin,event=event)
                for p in old:
                    self.rebind(old[p],self.refs[p])
                self.assert_blocked(audit.BAD_REVIEW,owner='候選審閱')

    def test_a13c_outer_hash_updated_but_old_row_rejected(self):
        stale = self.write(ORIGIN,{'rows':[{'path':ROW,'sha256':'8'*64}]})
        self.rebind(self.origin,stale)
        self.assert_blocked(audit.BAD_ROWS,owner='base-binding')

    def test_a13c_row_set_must_match_exactly(self):
        for rows in ([],[{'path':ROW,'sha256':SHA},{'path':'extra.pyd','sha256':SHA}]):
            with self.subTest(rows=rows):
                self.rebind(self.origin,self.write(ORIGIN,{'rows':rows}))
                self.assert_blocked(audit.BAD_ROWS)

    def test_disclosure_not_in_candidate_rejected(self):
        old = self.refs.copy()
        self.make_reviews(add_disclosure=False)
        for p in old:
            self.rebind(old[p],self.refs[p])
        self.assert_blocked(audit.BAD_BUNDLE)

    def test_v6_pin_and_both_packaged_model_attachments(self):
        paths = [f'packaging/ocr-models/{name}' for name in audit.ATTACHMENTS]
        refs = [self.write(p, f'附件 {i}\n') for i, p in enumerate(paths)]
        pin = self.write(audit.PIN, {slot:dict(file=Path(r['path']).name, sha256=r['sha256'])
                                    for slot, r in zip(('note','license'),refs,strict=True)})
        pkg = [{'path':f"_internal/worker-assets/models/{Path(r['path']).name}",'sha256':r['sha256']}
               for r in refs]
        old = self.refs['cpu']
        self.make_reviews(attachments=pkg)
        self.rebind(old,self.refs['cpu'])
        self.manifest['rows'].append(dict(**pin,profile='cpu',owner=audit.PIN,location='/pin',
                                         rule='x-tree-blob',git_blob=audit.worktree_blob_id(self.root/audit.PIN)))
        for slot, ref, bundled in zip(('note','license'),refs,pkg,strict=True):
            self.manifest['rows'].append(dict(**ref,profile='cpu',owner=audit.PIN,location=f'/{slot}',
                                             rule='bundled',bundle_path=bundled['path']))
        result = audit.audit(self.root,self.manifest)
        self.assertTrue(result['accepted'])
        self.assertFalse(result['completed'])  # 沒有 --git 時 pin 不列為通過。
        self.manifest['rows'][-1]['bundle_path'] = '_internal/worker-assets/licenses/PaddleOCR-LICENSE.txt'
        self.assert_blocked(audit.BAD_BUNDLE,owner=audit.PIN)

    def test_reference_without_rule_rejected(self):
        self.manifest['rows'][0].pop('rule')
        self.assert_blocked(audit.BAD_RULE)
        self.manifest['rows'][0]['rule']='未定義'
        self.assert_blocked(audit.BAD_RULE)

    def test_duplicate_extra_and_missing_rows_rejected(self):
        rows = self.manifest['rows']
        orig = rows[:]
        for trial,reason in ((orig+orig[:1],audit.BAD_DUPLICATE),
                             (orig+[{**orig[0],'location':'/evidence/99'}],audit.BAD_EXTRA),
                             (orig[1:],audit.BAD_MISSING)):
            with self.subTest(reason=reason):
                self.manifest['rows']=trial
                self.assert_blocked(reason)

    def test_windows_observation_native_sha_mismatch_rejected(self):
        for use_delayed in (False,True):
            with self.subTest(use_delayed=use_delayed):
                raw = {'check':'cpu-native-observation','records':{'example':{'binaries':{NATIVE:SHA}}}}
                if use_delayed:
                    raw['delayed_windows'] = {'loaded_modules':{NATIVE:'8'*64}}
                else:
                    raw['records']['example']['binaries'][NATIVE] = '8'*64
                self.rebind(self.obs,self.write(OBS,raw))
                self.assert_blocked(audit.BAD_NATIVE)

    def test_old_review_dir_requires_successful_native_or_row_proof(self):
        path = 'docs/development-records/runs/a12-fixed-review-2026-11-18/origin-known-review.json'
        new = self.write(path,{'rows':[{'path':ROW,'sha256':SHA}]})
        self.rebind(self.origin,new)
        row = next(r for r in self.manifest['rows'] if r['path']==path)
        self.assertTrue(audit.audit(self.root,self.manifest)['accepted'])
        row.update(rule='x-tree-blob',git_blob='0'*40)
        self.assert_blocked(audit.BAD_OLD)

    def test_git_rule_is_unexecuted_without_flag_and_rejects_missing_x(self):
        ref = self.write('evidence/tree.txt','範例')
        self.entries['base'][0]['evidence'].append(ref)
        self.update_registry()
        self.manifest['rows'].append(dict(**ref,profile='base',owner='base-binding',
                                         location='/evidence/5',rule='x-tree-blob',git_blob='1'*40))
        self.assert_blocked(audit.BAD_GIT)
        self.manifest['rows'][-1]['git_blob'] = audit.worktree_blob_id(self.root/ref['path'])
        r = audit.audit(self.root,self.manifest)
        self.assertTrue(r['accepted'])
        self.assertFalse(r['completed'])
        self.assertTrue(any(x['status']==audit.SKIP and x.get('path')==ref['path'] for x in r['rows']))
        r = audit.audit(self.root,self.manifest,git=True)
        self.assertFalse(r['accepted'])
        self.assertTrue(any(x['reason']==audit.BAD_GIT for x in r['rows']))

    def test_archive_and_catalog_identity_cannot_be_swapped(self):
        self.rebind(self.cat,self.write(CAT,dict(profile='base',source_commit='2'*40,
                                                 source_review=self.refs['base'])))
        self.assert_blocked(audit.BAD_CATALOG)


class CandidateBindingRepositoryTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform.startswith('linux'), '固定候選 CI 檢查使用 Linux')
    def test_a13b_frozen_repository_baseline(self):
        # B3-9h 重綁後改指新 X：改成要求全列通過（Git 樹僅 CI 外使用 --git），
        # 不要把新差異併入歷史例外。現階段核對每列、結果、路徑與摘要的穩定指紋；
        # 舊 A12 引用等本來就不合格，所以對 A13b 要求一致，不要求 accepted。
        fixture = ROOT/'tests/fixtures/candidate-binding'
        r = audit.audit(ROOT,audit.safe_json(fixture/'a13b-manifest.json'))
        frozen = audit.safe_json(fixture/'a13b-results.json')
        canonical = json.dumps(r,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
        self.assertEqual(len(r['rows']),frozen['rows'])
        self.assertEqual(hashlib.sha256(canonical).hexdigest(),frozen['report_sha256'])
        self.assertFalse(r['accepted'])
        self.assertFalse(r['completed'])
        self.assertEqual({row['owner'] for row in r['rows'] if row['reason']==audit.BAD_OLD},
                         {'base-cpython','base-tesseract-models'})
