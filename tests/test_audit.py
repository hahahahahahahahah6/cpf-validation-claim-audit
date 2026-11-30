import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from cpf_validation_claim_audit.audit import audit, claims, evidence, prose
from cpf_validation_claim_audit.phrases import CPFVALIDATION, NOCPFVALIDATION, GENERIC_NAMES, README_PROSE_BAN

class Tests(unittest.TestCase):
    def test_lists(self):
        for items, count in ((CPFVALIDATION,50),(NOCPFVALIDATION,24),(GENERIC_NAMES,24)):
            self.assertEqual(len(set(items)),count)
        self.assertFalse(set(CPFVALIDATION)&set(NOCPFVALIDATION))
        self.assertEqual(set(README_PROSE_BAN),set(CPFVALIDATION+NOCPFVALIDATION))
        for x in NOCPFVALIDATION: self.assertTrue(any(y in x for y in CPFVALIDATION))
        for x in GENERIC_NAMES: self.assertIn(x.replace('_',' '),CPFVALIDATION)
    def test_claims(self):
        for x in CPFVALIDATION:
            with self.subTest(x=x): self.assertEqual(claims(x),(True,False))
        for x in NOCPFVALIDATION:
            with self.subTest(x=x): self.assertEqual(claims(x),(False,True))
        self.assertEqual(claims(prose('```\nvalidate cpf\n```\n\n`no cpf validation`')),(False,True))
        for x,want in (('documented cpf validation claim false',(True,False)),('cpf validation claim audit',(True,False)),('documented no cpf validation claim false',(False,True))): self.assertEqual(claims(x),want)
    def test_stdnum(self):
        for x in ('from stdnum.br.cpf import validate as v\nv(x)','import stdnum.br.cpf as cp\ncp.is_valid(x)','from stdnum.br import cpf\ncpf.validate(x)','import stdnum.br\nstdnum.br.cpf.validate(x)','import stdnum\nstdnum.br.cpf.is_valid(x)','import stdnum.br as br\nbr.cpf.validate(x)'):
            with self.subTest(x=x): self.assertTrue(evidence(x))
        for x in ('validate(x)','unknown.validate(x)','from stdnum.br.cpf import validate\ndef validate(x): pass\nvalidate(x)','from stdnum.br import cpf\ncpf = x\ncpf.validate(x)'):
            with self.subTest(x=x): self.assertFalse(evidence(x))
        try:
            from stdnum.br import cpf
            from stdnum.exceptions import InvalidChecksum, InvalidLength, InvalidFormat
        except ImportError: return
        for x in ('11144477735','12345678909','39053344705','11111111111','22222222222','99999999999'): self.assertIs(cpf.is_valid(x),True)
        for x in ('11144477736','1114447773','111444777350','00000000000','',None,11144477735,b'11144477735'): self.assertIs(cpf.is_valid(x),False)
        for x in ('11144477735','111.444.777-35','111-444-777-35','111 444 777 35',' 11144477735','11144477735 '): self.assertEqual(cpf.validate(x),'11144477735')
        for x,err in (('11144477736',InvalidChecksum),('1114447773',InvalidLength),('111444777350',InvalidLength),('',InvalidFormat),('00000000000',InvalidFormat)):
            with self.assertRaises(err): cpf.validate(x)
        self.assertEqual(cpf._calc_check_digits('111444777'),'35'); self.assertEqual(cpf._calc_check_digits('123456789'),'09')
        self.assertFalse(hasattr(cpf,'calc_check_digits')); self.assertEqual(cpf.compact('111.444.777-35'),'11144477735')
        self.assertEqual(cpf.format('11144477735'),'111.444.777-35'); self.assertEqual(cpf.format('1114447773'),'111.444.77-73')
    def test_generic(self):
        for x in GENERIC_NAMES:
            with self.subTest(x=x):
                self.assertTrue(evidence('obj.'+x+'(a)')); self.assertTrue(evidence('from other import '+x+' as v\nv(a)')); self.assertFalse(evidence(x+'(a)'))
        for module,name in (('validators','cpf'),('idutils','is_cpf')):
            try: obj=__import__(module)
            except ImportError: continue
            self.assertFalse(hasattr(obj,name))
    def test_not_evidence(self):
        for x in ('from stdnum.br import cpf\ncpf.compact(x)','from stdnum.br import cpf\ncpf.format(x)','from stdnum.br import cpf\ncpf._calc_check_digits(x)','import re\nre.match(x,y)','import subprocess\nsubprocess.run(["validate_cpf"])','"validate_cpf(x)"','# validate_cpf(x)','def broken(:','len(x)==11','x.isdigit()','obj.lookup_cpf(x)','obj.generate_cpf()'):
            with self.subTest(x=x): self.assertFalse(evidence(x))
        for module in ('stdnum.luhn','stdnum.br.cnpj','stdnum.isin','validators','stdnum.pl.pesel','stdnum.fr.siren','stdnum.nl.bsn','stdnum.es.dni','stdnum.isni','idutils'):
            for name in ('validate','is_valid','calc_check_digits','isin','is_pmid','is_gnd','is_handle','is_rfc3987_iri','is_email','is_url','is_urn','is_lsid'):
                with self.subTest(module=module,name=name): self.assertFalse(evidence('import '+module+' as mod\nmod.'+name+'(x)'))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); (p/'README.md').write_text('validate cpf'); (p/'a.py').write_text('from stdnum.br import cpf'); (p/'b.py').write_text('cpf.validate(x)'); self.assertFalse(audit(p)['production_evidence'])
    def test_cli(self):
        def run(*args): return subprocess.run([sys.executable,'-m','cpf_validation_claim_audit',*args],capture_output=True,text=True)
        self.assertEqual(run('--version').stdout.strip(),'0.1.0'); self.assertEqual(run('audit','/missing/path').returncode,1)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); (p/'docs').mkdir(); (p/'docs'/'a.md').write_text('validate cpf'); self.assertEqual(run('audit',d).returncode,2)
            self.assertEqual(run('audit',d,'--ignore','docs','--ignore','other').returncode,0); self.assertEqual(len(json.loads(run('audit',d,'--json').stdout)['findings']),1)
            (p/'tests').mkdir(); (p/'tests'/'test_a.py').write_text('obj.validate_cpf(x)'); self.assertEqual(run('audit',d).returncode,0); self.assertEqual(run('audit',d,'--fail-on','medium').returncode,2)
        root=Path(__file__).resolve().parents[1]; self.assertEqual(run('audit',str(root)).returncode,0)
        text=(root/'README.md').read_text(); self.assertEqual(claims(prose(text)),(False,False))
        for x in ('cpf-validation-claim-audit','documented-cpf-validation-claim-false','documented-no-cpf-validation-claim-false'): self.assertNotIn(x,prose(text))
        self.assertNotIn('the phrase',text); self.assertNotIn('a tool that',text)
if __name__=='__main__': unittest.main()
