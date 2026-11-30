import unittest
import tempfile
from pathlib import Path
from zeroneura import Engine, Session

class TestEngine(unittest.TestCase):
    def setUp(self):
        self.e=Engine(':memory:',seed=1); self.e.load_default()
    def tearDown(self): self.e.close()
    def test_greeting(self): self.assertEqual(self.e.respond('Olá!').record_id,'hello')
    def test_paraphrase(self): self.assertEqual(self.e.respond('Cara, meu PC está travando demais').record_id,'pc-slow')
    def test_negative(self):
        self.assertEqual(self.e.respond('Eu não gosto de Python').record_id,'negative-python')
        self.assertEqual(self.e.respond('Eu gosto de Python').record_id,'positive-python')
    def test_unknown(self): self.assertEqual(self.e.respond('quantum zygote nebulosa').mode,'unknown')
    def test_expansion(self): self.assertIn('planta',self.e.lang.expand({'cacto'}))
    def test_context(self):
        s=Session(); self.e.respond('Meu PC está lento',s)
        self.assertEqual(self.e.respond('E o desempenho?',s).record_id,'pc-slow')
    def test_feedback(self):
        self.assertTrue(self.e.feedback('hello',True)); self.e.load_default()
        self.assertEqual(self.e.db.execute('select votes from records where id=?',('hello',)).fetchone()[0],1)
    def test_import_rollback(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'bad.jsonl'; p.write_text('{"id":"temp","questions":["xyz"],"answers":["xyz"]}\n{}\n')
            with self.assertRaises(ValueError): self.e.import_jsonl(p)
            self.assertIsNone(self.e.db.execute('select id from records where id="temp"').fetchone())
    def test_injection(self): self.e.respond('" OR * ( SELECT )')
    def test_cactus(self): self.assertEqual(self.e.respond('Posso irrigar cactos todos os dias?').record_id,'cactus-water')
    def test_generalize(self):
        self.assertEqual(self.e.respond('notebook').mode,'generalized')

if __name__=='__main__': unittest.main()
