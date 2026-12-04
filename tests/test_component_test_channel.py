"""B3-7b1 驗收：測試通道固定政策、效期上限、版次高水位與已保存目錄的拒絕門檻。

真實 Ed25519 簽署，所有私鑰都在測試內隨機產生，不寫入 repo。
每個反例使用獨立的 verifier，避免因前一個案例的版次高水位而誤判通過或失敗。
"""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import base64
import json
import pickle
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from desktop_app.components import test_channel
from desktop_app.components.catalog import (CatalogError, CatalogExpiredError, CatalogNotYetValidError,
                                            CatalogRevokedError, CatalogRollbackError, CatalogValidityError,
                                            CatalogVerifier, TrustPolicy, canonical_json)
from test_components import descriptor

NOW = datetime(2026, 12, 2, tzinfo=timezone.utc)
ISSUED = '2026-12-01T00:00:00Z'
EXPIRES = '2026-12-31T00:00:00Z'  # 與 ISSUED 恰為 30 天
EXPIRES_DT = datetime(2026, 12, 31, tzinfo=timezone.utc)
KEY_ID = test_channel.KEY_ID
OTHER_KEY_ID = 'cpu-test-2026-02'


def pub(key):
    return key.public_key().public_bytes_raw()


def channel_policy(keys, **changes):
    """沿用固定測試通道的識別、效期上限與離線旗標，只把金鑰換成測試內產生的金鑰。"""
    return replace(test_channel.policy(), keys={name: pub(key) for name, key in keys.items()}, **changes)


def components(**changes):
    """一筆合法的元件描述；來源為保留網域，與測試通道的允許來源一致。"""
    return [descriptor(**changes).to_dict()]


def make_payload(revision=1, issued_at=ISSUED, expires_at=EXPIRES, **changes):
    payload = dict(schema_version=1, catalog_id=test_channel.CATALOG_ID, revision=revision,
                   trust_policy_version=test_channel.POLICY_VERSION, issued_at=issued_at,
                   expires_at=expires_at, components=components(display_name='channel fixture'))
    payload.update(changes)
    return payload


def seal(key, payload, key_id=KEY_ID):
    """依現行格式簽署：對 canonical_json(payload) 的 UTF-8 bytes 做 Ed25519 簽章。"""
    signature = dict(key_id=key_id, algorithm='ed25519',
                     value=base64.b64encode(key.sign(canonical_json(payload))).decode('ascii'))
    return canonical_json(dict(payload=payload, signature=signature))


class ChannelPolicyTests(unittest.TestCase):
    def test_fixed_public_key_matches_fingerprint_and_is_ed25519(self):
        self.assertEqual(test_channel.public_fingerprint(), 'SHA256:WvmpCMIoCohrXB4McVTQaZfh2ePsAGEa64cbXqH761E')
        self.assertEqual(test_channel.public_fingerprint(), test_channel.PUBLIC_KEY_FINGERPRINT)
        raw = test_channel.public_key_bytes()
        self.assertEqual(len(raw), 32)
        # SSH wire-format blob 的末 32 bytes 就是 Ed25519 原始公鑰，獨立核對導出結果。
        blob = base64.b64decode(test_channel.PUBLIC_KEY_OPENSSH.split()[1], validate=True)
        self.assertEqual(blob[-32:], raw)

    def test_policy_fields_are_fixed(self):
        policy = test_channel.policy()
        self.assertEqual(policy.catalog_id, 'markitdown-cpu-test')
        self.assertEqual(policy.policy_version, 1)
        self.assertEqual(policy.minimum_revision, 1)
        self.assertEqual(policy.allowed_origins, ('https://example.invalid',))
        self.assertEqual(policy.max_validity_seconds, 30 * 24 * 60 * 60)
        self.assertIs(policy.offline_only, True)
        self.assertEqual(dict(policy.keys), {'cpu-test-2026-01': test_channel.public_key_bytes()})
        self.assertEqual(policy.revoked_keys, frozenset())

    def test_public_fingerprint_rejects_other_key_types(self):
        with self.assertRaises(ValueError):
            test_channel.public_fingerprint('ssh-rsa AAAAB3NzaC1yc2E')

    def test_pickle_roundtrip_keeps_offline_and_validity_fields(self):
        policy = test_channel.policy()
        restored = pickle.loads(pickle.dumps(policy))
        self.assertIs(restored.offline_only, True)
        self.assertEqual(restored.max_validity_seconds, 30 * 24 * 60 * 60)
        self.assertEqual(dict(restored.keys), dict(policy.keys))
        self.assertEqual(restored.allowed_origins, policy.allowed_origins)
        legacy = TrustPolicy(1, 'test-catalog', 1, {KEY_ID: pub(Ed25519PrivateKey.generate())}, frozenset(),
                             ('https://example.invalid',))
        restored_legacy = pickle.loads(pickle.dumps(legacy))
        self.assertIsNone(restored_legacy.max_validity_seconds)
        self.assertIs(restored_legacy.offline_only, False)

    def test_legacy_policy_defaults_keep_previous_behavior(self):
        key = Ed25519PrivateKey.generate()
        legacy = TrustPolicy(1, 'test-catalog', 1, {KEY_ID: pub(key)}, frozenset(), ('https://example.invalid',))
        self.assertIsNone(legacy.max_validity_seconds)
        self.assertIs(legacy.offline_only, False)
        # 舊政策沒有效期上限：一年有效期的目錄照常通過。
        long_payload = make_payload(catalog_id='test-catalog', expires_at='2027-12-01T00:00:00Z')
        self.assertEqual(CatalogVerifier(legacy, lambda: NOW).load(seal(key, long_payload)).revision, 1)

    def test_new_policy_fields_are_validated(self):
        key = Ed25519PrivateKey.generate()
        base = channel_policy({KEY_ID: key})
        for changes in ({'max_validity_seconds': 0}, {'max_validity_seconds': -1},
                        {'max_validity_seconds': True}, {'max_validity_seconds': 1.5},
                        {'offline_only': 'yes'}, {'offline_only': 1}):
            with self.subTest(changes=changes), self.assertRaises(CatalogError):
                replace(base, **changes)


class CatalogRulesTests(unittest.TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.policy = channel_policy({KEY_ID: self.key})

    def fresh(self, policy=None, clock=NOW):
        return CatalogVerifier(policy or self.policy, lambda: clock)

    def test_valid_signature_passes(self):
        catalog = self.fresh().load(seal(self.key, make_payload()))
        self.assertEqual((catalog.catalog_id, catalog.revision, len(catalog.components)), ('markitdown-cpu-test', 1, 1))

    def test_flipped_bit_in_signed_payload_is_rejected(self):
        raw = seal(self.key, make_payload())
        self.assertIn(b'channel fixture', raw)
        # 'c' 與 'd' 只差最低一個位元，JSON 結構不變，失敗原因只能是簽章不符。
        tampered = raw.replace(b'channel fixture', b'dhannel fixture', 1)
        self.assertEqual(len(tampered), len(raw))
        self.assertEqual(self.fresh().load(raw).revision, 1)
        with self.assertRaises(CatalogError):
            self.fresh().load(tampered)

    def test_corrupted_signature_is_rejected(self):
        envelope = json.loads(seal(self.key, make_payload()))
        good = base64.b64decode(envelope['signature']['value'])
        flipped = bytes([good[0] ^ 0x01]) + good[1:]
        for value in (base64.b64encode(flipped).decode('ascii'), 'not base64!!',
                      base64.b64encode(good[:48]).decode('ascii')):
            with self.subTest(value=value[:
                12]):
                envelope['signature']['value'] = value
                with self.assertRaises(CatalogError):
                    self.fresh().load(canonical_json(envelope))

    def test_thirty_day_validity_boundary(self):
        self.assertEqual(self.fresh().load(seal(self.key, make_payload())).revision, 1)
        too_long = seal(self.key, make_payload(expires_at='2026-12-31T00:00:01Z'))
        with self.assertRaises(CatalogError):
            self.fresh().load(too_long)

    def test_expiry_boundary_is_strict(self):
        raw = seal(self.key, make_payload())
        self.assertEqual(self.fresh(clock=EXPIRES_DT - timedelta(seconds=1)).load(raw).revision, 1)
        with self.assertRaises(CatalogError):
            self.fresh(clock=EXPIRES_DT).load(raw)

    def test_minimum_revision_boundary(self):
        policy = channel_policy({KEY_ID: self.key}, minimum_revision=5)
        with self.assertRaises(CatalogError):
            self.fresh(policy).load(seal(self.key, make_payload(revision=4)))
        self.assertEqual(self.fresh(policy).load(seal(self.key, make_payload(revision=5))).revision, 5)
        self.assertEqual(self.fresh(policy).load(seal(self.key, make_payload(revision=6))).revision, 6)

    def test_same_revision_different_payload_is_rejected(self):
        verifier = self.fresh()
        verifier.load(seal(self.key, make_payload(revision=2)))
        changed = make_payload(revision=2, components=components(display_name='changed under same revision'))
        with self.assertRaises(CatalogError):
            verifier.load(seal(self.key, changed))

    def test_same_revision_whitespace_only_difference_is_accepted(self):
        raw = seal(self.key, make_payload(revision=2))
        pretty = json.dumps(json.loads(raw), indent=2).encode('utf-8')
        self.assertNotEqual(raw, pretty)
        verifier = self.fresh()
        verifier.load(raw)
        self.assertEqual(verifier.load(pretty).revision, 2)

    def test_impostor_with_same_key_id_is_rejected(self):
        # 使用內建的真實公鑰驗證：攻擊者即使持有相同 key_id，只要私鑰不同就無法通過。
        impostor = Ed25519PrivateKey.generate()
        with self.assertRaises(CatalogError):
            CatalogVerifier(test_channel.policy(), lambda: NOW).load(seal(impostor, make_payload()))

    def test_revoked_key_is_rejected(self):
        policy = channel_policy({KEY_ID: self.key}, revoked_keys=frozenset({KEY_ID}))
        with self.assertRaises(CatalogError):
            self.fresh(policy).load(seal(self.key, make_payload()))

    def test_two_public_keys_coexist_and_each_signs_its_own_id(self):
        second = Ed25519PrivateKey.generate()
        policy = channel_policy({KEY_ID: self.key, OTHER_KEY_ID: second})
        verifier = self.fresh(policy)
        self.assertEqual(verifier.load(seal(self.key, make_payload(revision=1), KEY_ID)).revision, 1)
        self.assertEqual(verifier.load(seal(second, make_payload(revision=2), OTHER_KEY_ID)).revision, 2)
        with self.assertRaises(CatalogError):
            self.fresh(policy).load(seal(self.key, make_payload(), OTHER_KEY_ID))

    def test_channel_and_policy_version_mismatch_rejected(self):
        for changes in ({'catalog_id': 'other-catalog'}, {'trust_policy_version': 2}):
            with self.subTest(changes=changes), self.assertRaises(CatalogError):
                self.fresh().load(seal(self.key, make_payload(**changes)))


class SavedCatalogThresholdTests(unittest.TestCase):
    """observe_saved 只能設定拒絕門檻，不能授權安裝；失敗時不得改變已見版次。"""

    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.policy = channel_policy({KEY_ID: self.key})
        self.expired = seal(self.key, make_payload(revision=3, issued_at='2026-11-01T00:00:00Z',
                                                   expires_at='2026-11-30T00:00:00Z'))

    def fresh(self):
        return CatalogVerifier(self.policy, lambda: NOW)

    def test_expired_saved_catalog_sets_threshold_but_cannot_authorize_install(self):
        verifier = self.fresh()
        self.assertIsNone(verifier.observe_saved(self.expired))
        with self.assertRaises(CatalogError):
            verifier.load(self.expired)
        with self.assertRaises(CatalogError):
            verifier.load(seal(self.key, make_payload(revision=2)))
        with self.assertRaises(CatalogError):
            verifier.load(seal(self.key, make_payload(revision=3, components=components(display_name='other'))))

    def test_observe_saved_same_content_is_allowed_and_only_whitespace_differs(self):
        verifier = self.fresh()
        verifier.observe_saved(self.expired)
        self.assertIsNone(verifier.observe_saved(json.dumps(json.loads(self.expired), indent=2).encode('utf-8')))

    def test_observe_saved_rejects_bad_saved_catalog_without_changing_state(self):
        envelope = json.loads(self.expired)
        envelope['signature']['value'] = base64.b64encode(b'\x00' * 64).decode('ascii')
        bad_inputs = {
            'bad signature': canonical_json(envelope),
            'wrong channel': seal(self.key, make_payload(revision=3, catalog_id='other-catalog',
                                                       issued_at='2026-11-01T00:00:00Z', expires_at='2026-11-30T00:00:00Z')),
        }
        for name, raw in bad_inputs.items():
            with self.subTest(name=name):
                verifier = self.fresh()
                with self.assertRaises(CatalogError):
                    verifier.observe_saved(raw)
                # 失敗後不得設定門檻：較低版次仍然可以正常載入（驗證時間內有效）。
                self.assertEqual(verifier.load(seal(self.key, make_payload(revision=1))).revision, 1)

    def test_observe_saved_revoked_key_is_rejected(self):
        policy = replace(self.policy, revoked_keys=frozenset({KEY_ID}))
        with self.assertRaises(CatalogError):
            CatalogVerifier(policy, lambda: NOW).observe_saved(self.expired)


class ClockSkewAndCategoryTests(unittest.TestCase):
    """B3-7b1-2：時鐘誤差邊界、observe_saved 的版次倒退，以及各種拒絕原因的子類別。"""

    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.policy = channel_policy({KEY_ID: self.key})

    def at(self, issued_at, *, expires_at=EXPIRES, clock=NOW):
        return CatalogVerifier(self.policy, lambda: clock), seal(self.key, make_payload(issued_at=issued_at, expires_at=expires_at))

    def test_issued_exactly_five_minutes_ahead_is_accepted(self):
        verifier, raw = self.at('2026-12-02T00:05:00Z')
        self.assertEqual(verifier.load(raw).revision, 1)

    def test_issued_one_second_beyond_skew_is_not_yet_valid(self):
        verifier, raw = self.at('2026-12-02T00:05:01Z')
        with self.assertRaises(CatalogNotYetValidError):
            verifier.load(raw)

    def test_observe_saved_clock_skew_boundary_matches_load(self):
        verifier, raw = self.at('2026-12-02T00:05:00Z')
        self.assertIsNone(verifier.observe_saved(raw))
        verifier, raw = self.at('2026-12-02T00:05:01Z')
        with self.assertRaises(CatalogNotYetValidError):
            verifier.observe_saved(raw)

    def test_observe_saved_higher_revision_then_lower_is_rejected(self):
        verifier = CatalogVerifier(self.policy, lambda: NOW)
        verifier.observe_saved(seal(self.key, make_payload(revision=3)))
        with self.assertRaises(CatalogRollbackError):
            verifier.observe_saved(seal(self.key, make_payload(revision=2)))
        with self.assertRaises(CatalogRollbackError):
            verifier.load(seal(self.key, make_payload(revision=2)))

    def test_rejection_categories_are_distinguishable(self):
        expired = seal(self.key, make_payload(issued_at='2026-10-01T00:00:00Z', expires_at='2026-10-31T00:00:00Z'))
        revoked = channel_policy({KEY_ID: self.key}, revoked_keys=frozenset({KEY_ID}))
        cases = [
            (CatalogVerifier(self.policy, lambda: NOW), expired, CatalogExpiredError),
            (CatalogVerifier(revoked, lambda: NOW), seal(self.key, make_payload()), CatalogRevokedError),
            (CatalogVerifier(channel_policy({KEY_ID: self.key}, minimum_revision=5), lambda: NOW),
             seal(self.key, make_payload(revision=4)), CatalogRollbackError),
            (CatalogVerifier(self.policy, lambda: NOW), seal(self.key, make_payload(expires_at='2027-02-01T00:00:00Z')),
             CatalogValidityError),
            (CatalogVerifier(self.policy, lambda: NOW), seal(self.key, make_payload(issued_at='2026-12-02T00:10:00Z')),
             CatalogNotYetValidError),
        ]
        for verifier, raw, expected in cases:
            with self.subTest(expected=expected.__name__), self.assertRaises(expected) as caught:
                verifier.load(raw)
            self.assertIs(type(caught.exception), expected)
        # 簽章錯、他鑰與 schema 錯都只是一般 CatalogError，不屬於合法但不可用的類別，呼叫端視為損毀。
        verifier = CatalogVerifier(self.policy, lambda: NOW)
        for raw in (seal(Ed25519PrivateKey.generate(), make_payload()), seal(self.key, make_payload(), OTHER_KEY_ID)):
            with self.subTest(raw=raw[:
                16]), self.assertRaises(CatalogError) as caught:
                verifier.load(raw)
            self.assertIs(type(caught.exception), CatalogError)
            self.assertNotIsInstance(caught.exception, (CatalogExpiredError, CatalogRevokedError, CatalogRollbackError,
                                                        CatalogNotYetValidError, CatalogValidityError))

    def test_observe_saved_sets_threshold_for_over_cap_catalog_but_load_rejects_it(self):
        raw = seal(self.key, make_payload(revision=4, issued_at='2026-11-01T00:00:00Z', expires_at='2026-12-02T00:00:01Z'))
        verifier = CatalogVerifier(self.policy, lambda: NOW)
        self.assertIsNone(verifier.observe_saved(raw))
        with self.assertRaises(CatalogValidityError):
            verifier.load(raw)
        with self.assertRaises(CatalogRollbackError):
            verifier.load(seal(self.key, make_payload(revision=3)))


class ObserveSavedStateTests(unittest.TestCase):
    """B3-7b1-3：unusable 的目錄何時設定已見版次門檻。

    撤銷與尚未生效的目錄在 observe_saved 中於更新版次前丟出，因此不設門檻；
    效期超過上限的目錄只設門檻、不授權。以另一把仍受信任的金鑰驗證後續低版次是否被接受。
    """

    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.other = Ed25519PrivateKey.generate()
        self.keys = {KEY_ID: self.key, OTHER_KEY_ID: self.other}

    def test_observe_of_revoked_catalog_sets_no_threshold(self):
        policy = channel_policy(self.keys, revoked_keys=frozenset({KEY_ID}))
        verifier = CatalogVerifier(policy, lambda: NOW)
        with self.assertRaises(CatalogRevokedError):
            verifier.observe_saved(seal(self.key, make_payload(revision=5)))
        self.assertEqual(verifier.load(seal(self.other, make_payload(revision=3), OTHER_KEY_ID)).revision, 3)

    def test_observe_of_not_yet_valid_catalog_sets_no_threshold(self):
        verifier = CatalogVerifier(channel_policy(self.keys), lambda: NOW)
        future = make_payload(revision=5, issued_at='2026-12-03T00:00:00Z', expires_at='2027-01-01T00:00:00Z')
        with self.assertRaises(CatalogNotYetValidError):
            verifier.observe_saved(seal(self.key, future))
        self.assertEqual(verifier.load(seal(self.other, make_payload(revision=3), OTHER_KEY_ID)).revision, 3)

    def test_observe_of_over_cap_catalog_sets_threshold_but_never_authorizes(self):
        verifier = CatalogVerifier(channel_policy(self.keys), lambda: NOW)
        over_cap = make_payload(revision=5, expires_at='2027-03-01T00:00:00Z')  # 超過 30 天上限
        self.assertIsNone(verifier.observe_saved(seal(self.key, over_cap)))
        with self.assertRaises(CatalogRollbackError):
            verifier.load(seal(self.other, make_payload(revision=3), OTHER_KEY_ID))
        with self.assertRaises(CatalogValidityError):
            verifier.load(seal(self.key, over_cap))


if __name__ == '__main__':
    unittest.main()
