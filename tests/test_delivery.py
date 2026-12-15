"""Prove product selection excludes private working state, with actual local Git objects."""
import hashlib, importlib.util, json, os, subprocess, sys, tempfile, unittest, zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
from test_pe_recon import make_pe
spec=importlib.util.spec_from_file_location('delivery',ROOT/'scripts/build_release.py')
builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)

class ProductTests(unittest.TestCase):
    @unittest.skipUnless(os.name=='nt','Windows product entrypoints')
    def test_actual_extracted_selftest_and_plan(self):
        ps=os.environ.get('PSHOST','powershell.exe')
        with tempfile.TemporaryDirectory(prefix='Reverse product ! ') as td:
            base=Path(td); archive=base/'product.zip';builder.build(ROOT,archive)
            with zipfile.ZipFile(archive) as z:z.extractall(base)
            version=(ROOT/'VERSION').read_text(encoding='utf-8-sig').strip()
            product=base/f'Reverse-This-{version}'
            for switch in ('-SelfTest','-Plan'):
                result=subprocess.run([ps,'-NoProfile','-ExecutionPolicy','Bypass','-File',str(product/'Install-Modkit.ps1'),switch],capture_output=True,text=True,
                                      encoding='utf-8',errors='replace',timeout=30)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            for switch in ('-Test','-Apply'):
                result=subprocess.run([ps,'-NoProfile','-ExecutionPolicy','Bypass','-File',str(product/'Maintain.ps1'),switch],capture_output=True,text=True,
                                      encoding='utf-8',errors='replace',timeout=30)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertIn('packaged checks ok', subprocess.run(
                [ps,'-NoProfile','-ExecutionPolicy','Bypass','-File',str(product/'Maintain.ps1'),'-Test'],
                capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=30).stdout)
            self.assertFalse((product/'sandbox').exists(),'Read-only entrypoints wrote product state')
            # The bundle calls this updater; it must accept the encyclopedia and kit paths too.
            digest=hashlib.sha256(archive.read_bytes()).hexdigest()
            deployed=base/'deployed'
            result=subprocess.run([ps,'-NoProfile','-ExecutionPolicy','Bypass','-File',str(ROOT/'Update-ReverseThis.ps1'),
                                   '-Destination',str(deployed),'-Archive',str(archive),'-Sha256',digest],capture_output=True,text=True,
                                  encoding='utf-8',errors='replace',timeout=120)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertEqual((deployed/'VERSION').read_text(encoding='utf-8-sig').strip(),version)
            self.assertTrue((deployed/'context7.json').is_file())
            self.assertTrue((deployed/'encyclopedia/README.md').is_file())
            self.assertTrue((deployed/'kit/README.md').is_file())

            # Helpers must run from the extracted payload without the source checkout on sys.path.
            # pe_recon is stdlib-only; aob_gen is shipped but its Capstone engine is an
            # installed catalog tool, so packaging is proven without assuming that runtime.
            sample=base/'sample.exe';sample.write_bytes(make_pe())
            result=subprocess.run([sys.executable,str(product/'kit/pe_recon.py'),str(sample)],capture_output=True,text=True,
                                  encoding='utf-8',errors='replace',timeout=30,cwd=str(base))
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            json.loads(result.stdout)
            result=subprocess.run([sys.executable,str(product/'kit/aob_gen.py'),'--help'],capture_output=True,text=True,
                                  encoding='utf-8',errors='replace',timeout=30,cwd=str(base))
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            result=subprocess.run([sys.executable,str(product/'scripts/check_upstreams.py'),'--offline','--json'],
                                  capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=30,cwd=str(base))
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertEqual(len(json.loads(result.stdout)),8)

    def test_every_installed_kit_script_ships_in_the_product(self):
        # A local-script entry (and its extra_scripts, such as the forge-mcp bridge) installs from the archive.
        catalog=json.loads((ROOT/'catalog/tools.json').read_text(encoding='utf-8'))
        for tool in catalog['tools']:
            if tool['method']=='local-script':
                for rel in [tool['script'],*tool.get('extra_scripts',[])]:
                    self.assertIn(rel,builder.PRODUCT_FILES,tool['id'])

    def test_frozen_product_reproducible_private_files_absent_and_existing_output_preserved(self):
        with tempfile.TemporaryDirectory(prefix='Reverse ! ') as td:
            root=Path(td)
            def git(*args):
                return subprocess.run(['git','-C',str(root),*args],check=True,capture_output=True)
            git('init','-q');git('config','user.name','Fixture');git('config','user.email','fixture@example.invalid')
            for name in builder.PRODUCT_FILES|builder.ENCYCLOPEDIA_REQUIRED|{'catalog/tools.json','STATE.md','CHANGELOG.txt','tests/private.py','docs/CHANGELOG.md','docs/superpowers/plans/agent-plan.md'}:
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('1.0.0' if name=='VERSION' else 'original')
            git('add','.');git('commit','-qm','fixture')
            (root/'docs/private.txt').write_text('untracked private');(root/'sandbox').mkdir();(root/'sandbox/secret.txt').write_text('private')
            (root/'README.md').write_text('uncommitted change')
            a=root/'a.zip';b=root/'b.zip'
            receipt=builder.build(root,a);builder.build(root,b)
            self.assertEqual(a.read_bytes(),b.read_bytes())
            with zipfile.ZipFile(a) as archive:
                prefix='Reverse-This-1.0.0/'
                names={n.removeprefix(prefix) for n in archive.namelist()}
                self.assertEqual(names,builder.PRODUCT_FILES|builder.ENCYCLOPEDIA_REQUIRED|{'catalog/tools.json','RELEASE.json'})
                self.assertEqual(archive.read(prefix+'README.md'),b'original')
                manifest=json.loads(archive.read(prefix+'RELEASE.json'))
                self.assertEqual(manifest['commit'],receipt['commit'])
                for row in manifest['files']:
                    self.assertEqual(row['sha256'],hashlib.sha256(archive.read(prefix+row['path'])).hexdigest())
            before=a.read_bytes()
            with self.assertRaises(FileExistsError):builder.build(root,a)
            self.assertEqual(a.read_bytes(),before)

class ReleaseWorkflowTests(unittest.TestCase):
    def test_only_a_green_untagged_main_sha_publishes_and_the_job_never_skips(self):
        wf=(ROOT/'.github/workflows/release.yml').read_text(encoding='utf-8')
        for gate in ("workflows: [ci]","conclusion == 'success'","event == 'push'",'if [ "$main" != "$SHA" ]',
                     'git ls-remote --tags origin','r["name"] != "Publish release"','sha256sum -c SHA256SUMS.txt','actions/attest-build-provenance@'):
            self.assertIn(gate,wf)
        # A skipped run is filed under main's newest commit and fails its exact-SHA verdict.
        self.assertNotIn('\n    if: github.event.workflow_run',wf)
        self.assertIn('if [ "$CI_GREEN" != "true" ]',wf)
        for forbidden in ('gh release delete','--clobber','git push --force','git tag -f'):self.assertNotIn(forbidden,wf)

class UpdaterNetworkTests(unittest.TestCase):
    def test_updater_network_calls_are_bounded(self):
        # Under PowerShell 7 an unbounded Invoke-WebRequest never gives up on a stalled
        # connection; the installer's curl stall limits (1.18.1) apply to the updater too.
        text=(ROOT/'Update-ReverseThis.ps1').read_text(encoding='utf-8')
        code=[line for line in text.splitlines() if not line.lstrip().startswith('#')]
        code='\n'.join(code)
        self.assertNotIn('Invoke-WebRequest',code)
        for flag in ('--speed-limit','--speed-time','--connect-timeout',"--proto '=https'"):self.assertIn(flag,text)
        for line in text.splitlines():
            if 'Invoke-RestMethod' in line:self.assertIn('-TimeoutSec',line)

if __name__=='__main__':unittest.main()
