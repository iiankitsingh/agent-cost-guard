import unittest,os
from pathlib import Path
from fractions import Fraction as F
from study import partition,decision,p90,summarize,encoded,prepare,ROOT

class Controls(unittest.TestCase):
    def test_remainder_partition(self):self.assertEqual(partition('abcdefghij',4),['ab','cde','fg','hij'])
    def test_nonempty_guard(self):
        with self.assertRaises(ValueError):partition('a',2)
    def test_unicode_split_and_byte_identity(self):
        s='👩\u200d🔬café漢字';parts=partition(s,4);self.assertEqual(''.join(parts),s);self.assertEqual(sum(len(x.encode()) for x in parts)+6,len('\r\n'.join(parts).encode()))
    def test_cap_equality(self):self.assertEqual(decision(32,32,32),'true_accept');self.assertEqual(decision(32,33,32),'false_accept');self.assertEqual(decision(33,32,32),'false_reject')
    def test_quantile_and_signed_delta(self):
        self.assertEqual(p90(list(range(10))),8);s=summarize([(5,4,8,True),(3,4,7,True),(2,2,3,True),(1,1,1,False)]);self.assertEqual(s[:6],[4,1,1,2,3,1]);self.assertEqual(F(s[6]),0);self.assertEqual(F(s[7]),F(1,2))
    def test_actual_nonadditive_local_encoding(self):
        _,enc,_=prepare(ROOT,Path(os.environ['TIKTOKEN_CACHE_DIR']))
        for e in enc.values():
            p=partition('hello',2);full,_=encoded(e,'hello');parts=[encoded(e,x)[0] for x in p];self.assertNotEqual(full,parts[0]+parts[1]);self.assertEqual(b''.join(e.decode_single_token_bytes(t) for t in full),b'hello')

if __name__=='__main__':unittest.main()
