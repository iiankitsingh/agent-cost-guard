import unittest,unicodedata
from unittest.mock import patch
from study import encoding,baseline,decision
from corpus import documents
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.enc=[encoding('cl100k_base'),encoding('o200k_base')]
    def roundtrip(self,t):
        for a in self.enc:
            ts=a.encode_ordinary(t); self.assertEqual(b''.join(a.decode_single_token_bytes(x) for x in ts),t.encode()); self.assertLessEqual(len(ts),len(t.encode()))
    def test_empty(self):
        self.roundtrip(''); self.assertEqual(baseline()(''),0)
    def test_nfc_nfd(self):
        for t in ('café',unicodedata.normalize('NFD','café')): self.roundtrip(t)
    def test_emoji(self): self.roundtrip('👩🏽‍🔬👨‍👩‍👦🇮🇳')
    def test_literal_special(self): self.roundtrip('<|endoftext|>')
    def test_budget_equality(self):
        self.assertEqual(decision(5,5,5),'true_accept'); self.assertEqual(decision(5,6,5),'false_accept'); self.assertEqual(decision(6,5,5),'false_reject')
    def test_bytes(self): self.assertEqual(len('aé界😀'.encode()),10); self.roundtrip('aé界😀')
    def test_version(self):
        with patch('study.metadata.version',return_value='0.0'):
            with self.assertRaises(AssertionError): encoding('cl100k_base')
    def test_corpus(self):
        dd=list(documents()); self.assertEqual(len(dd),480); self.assertEqual(len({x[-1] for x in dd}),480)
if __name__=='__main__': unittest.main()
