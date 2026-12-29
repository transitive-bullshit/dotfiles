"""Test configuration preservation and Git sync through disposable checkouts."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
SKILLS = Path(os.environ.get('AGENT_SKILLS_REPO', str(REPO.parent / 'skills'))).resolve()


def load_module(path):
    spec = importlib.util.spec_from_file_location('agent_environment_test', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git(repo, *args):
    result = subprocess.run(['git', '-C', str(repo), '-c', 'user.name=Installer Test', '-c', 'user.email=test@example.invalid',
                             '-c', 'commit.gpgsign=false', *args], text=True, capture_output=True)
    if result.returncode:
        raise AssertionError(result.stderr)
    return result.stdout.strip()


class EnvironmentTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name).resolve()
        self.repo, self.skills, self.home = self.root / 'dotfiles', self.root / 'skills', self.root / 'home'
        (self.repo / 'scripts').mkdir(parents=True)
        (self.skills / 'scripts').mkdir(parents=True)
        self.home.mkdir()
        shutil.copy2(REPO / 'scripts/agent_env.py', self.repo / 'scripts/agent_env.py')
        shutil.copy2(SKILLS / 'scripts/skillset.py', self.skills / 'scripts/skillset.py')
        for agent, filename in [('codex', 'AGENTS.md'), ('claude', 'CLAUDE.md')]:
            directory = self.repo / 'agents' / agent
            directory.mkdir(parents=True)
            (directory / filename).write_text('Shared instructions\n')
        (self.repo / 'agents/preferences.json').write_text(json.dumps({'codex': {'personality': 'repo-personality', 'tui.animations': False}, 'claude': {'theme': 'light'}}))
        (self.repo / 'agents/profiles.json').write_text(json.dumps({
            'mac': {'skills': 'mac', 'agents': ['codex', 'claude'], 'localBrowserCdp': True},
            'cloud': {'skills': 'cloud', 'agents': ['codex'], 'settings': False},
        }))
        self.manifest = {'version': 1, 'skills': {}, 'profiles': {'mac': {'skills': ['alpha', 'beta']}, 'cloud': {'skills': ['alpha']}}}
        for name in ['alpha', 'beta']:
            directory = self.skills / 'skills' / name
            directory.mkdir(parents=True)
            (directory / 'SKILL.md').write_text(f'---\nname: {name}\ndescription: Test\n---\n')
            self.manifest['skills'][name] = {'path': 'skills/' + name, 'origin': {'kind': 'personal'}, 'requires': []}
        (self.skills / 'skills.json').write_text(json.dumps(self.manifest))

    def cli(self, *args, success=True):
        result = subprocess.run([sys.executable, str(self.repo / 'scripts/agent_env.py'), *args,
                                 '--target-home', str(self.home), '--skip-tools'], capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result

    def test_existing_configuration_is_preserved(self):
        codex = self.home / '.codex/config.toml'
        codex.parent.mkdir()
        raw = '# Important comment\nmodel = "old-model"\nsandbox_mode = "workspace-write"\n\n[projects."/local/path"]\ntrust_level = "trusted"\n\n[mcp_servers.example]\nhttp_headers = { Authorization = "test-secret-placeholder" }\n\n[tui]\nanimations = true\nstatus_line = [\n  "model",\n  "context-window"\n]\n'
        codex.write_text(raw)
        claude = self.home / '.claude/settings.json'
        claude.parent.mkdir()
        claude.write_text(json.dumps({'theme': 'dark', 'env': {'LOCAL_TOKEN': 'test-private-value'}, 'permissions': {'allow': ['Read']}}))
        self.cli('apply', '--adopt')
        expected = tomllib.loads(raw)
        expected['personality'] = 'repo-personality'
        expected['tui']['animations'] = False
        self.assertEqual(tomllib.loads(codex.read_text()), expected)
        self.assertIn('# Important comment', codex.read_text())
        after = json.loads(claude.read_text())
        self.assertEqual(after['env'], {'LOCAL_TOKEN': 'test-private-value'})
        self.assertEqual(after['permissions'], {'allow': ['Read']})
        self.assertEqual(after['theme'], 'light')
        self.assertTrue((self.home / '.codex/AGENTS.md').is_symlink())
        self.assertIn('Already applied', self.cli('apply').stdout)
        command = self.home / '.local/bin/agent-env'
        result = subprocess.run([str(command), 'doctor', '--target-home', str(self.home), '--skip-tools'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_app_setting_drift_requires_capture_or_explicit_adoption(self):
        self.cli('apply')
        config = self.home / '.codex/config.toml'
        config.write_text(config.read_text().replace('repo-personality', 'app-personality'))
        result = self.cli('apply', success=False)
        self.assertIn('changed outside dotfiles', result.stderr)
        self.assertIn('app-personality', config.read_text())
        self.assertIn('Portable setting drift', self.cli('doctor', success=False).stderr)
        self.cli('export-config', '--write')
        captured = json.loads((self.repo / 'agents/preferences.json').read_text())
        self.assertEqual(captured['codex']['personality'], 'app-personality')
        self.cli('apply')

    def test_status_reports_pending_work_without_failing_or_writing(self):
        self.assertIn('Error:', self.cli('status', success=False).stderr)  # Not Git checkouts yet
        for repo in (self.repo, self.skills):
            (repo / '.gitignore').write_text('__pycache__/\n')
            git(repo, 'init', '--initial-branch=main')
            git(repo, 'add', '.')
            git(repo, 'commit', '-m', 'Baseline')
        self.assertIn('link: .codex/AGENTS.md', self.cli('status').stdout)
        self.assertEqual(list(self.home.iterdir()), [])
        self.cli('apply')
        self.assertIn('Nothing to commit or apply', self.cli('status').stdout)

        (self.skills / 'new.txt').write_text('Local\n')
        dirty = self.cli('status').stdout
        self.assertIn('Skills: main\n  ?? new.txt', dirty)
        self.assertNotIn('Nothing to commit', dirty)
        git(self.skills, 'add', '.')
        git(self.skills, 'commit', '-m', 'Local')
        self.assertIn('Nothing to commit or apply', self.cli('status').stdout)

        config = self.home / '.codex/config.toml'
        config.write_text(config.read_text().replace('repo-personality', 'app-personality'))
        conflict = self.cli('status').stdout
        self.assertIn('Conflicts blocking apply:', conflict)
        self.assertIn('codex.personality changed outside dotfiles', conflict)

    def test_status_colors_only_capable_terminals(self):
        module = load_module(self.repo / 'scripts/agent_env.py')
        red, green = '\033[31m{}\033[m'.format, '\033[32m{}\033[m'.format
        with mock.patch.object(module.sys, 'stdout') as stdout, mock.patch.dict(os.environ, {'TERM': 'xterm', 'NO_COLOR': ''}):
            stdout.isatty.return_value = True
            self.assertEqual(module.paint_change('MM file'), green('M') + red('M') + ' file')
            self.assertEqual(module.paint_change(' M file'), ' ' + red('M') + ' file')
            self.assertEqual(module.paint_change('?? file'), red('??') + ' file')
            self.assertEqual(module.paint_change('UU file'), red('UU') + ' file')
            self.assertEqual(module.paint_branch('main...origin/main [ahead 1, behind 2]'),
                             'main...origin/main [' + green('ahead 1') + ', ' + red('behind 2') + ']')
            for name, value in (('NO_COLOR', '1'), ('TERM', 'dumb')):
                with mock.patch.dict(os.environ, {name: value}):
                    self.assertEqual(module.paint_change('MM file'), 'MM file')
            stdout.isatty.return_value = False
            self.assertEqual(module.paint_change('MM file'), 'MM file')

    def test_default_models_and_service_tier_stay_local_with_legacy_receipt(self):
        self.cli('apply')
        codex, claude = self.home / '.codex/config.toml', self.home / '.claude/settings.json'
        receipt = self.home / '.local/state/agent-env/environment.json'
        legacy = json.loads(receipt.read_text())
        legacy['preferences']['codex'].update({'model': 'previously-managed', 'service_tier': 'previously-managed'})
        receipt.write_text(json.dumps(legacy))
        managed, settings = codex.read_text(), json.loads(claude.read_text())
        for model in ['first-model', 'second-model']:
            with self.subTest(model=model):
                codex.write_text(f'model = "{model}"\nservice_tier = "{model}-tier"\n' + managed)
                claude.write_text(json.dumps({**settings, 'model': model}))
                before = codex.read_text(), claude.read_text()
                self.cli('doctor')
                self.assertNotIn(model, self.cli('export-config', '--write').stdout)
                self.assertNotIn(model, (self.repo / 'agents/preferences.json').read_text())
                self.cli('apply')
                self.assertEqual((codex.read_text(), claude.read_text()), before)
                recorded = json.loads(receipt.read_text())['preferences']['codex']
                self.assertNotIn('model', recorded)
                self.assertNotIn('service_tier', recorded)

    def test_reasoning_effort_stays_local_with_legacy_receipt(self):
        self.cli('apply')
        config = self.home / '.codex/config.toml'
        managed = config.read_text()
        self.assertNotIn('model_reasoning_effort', tomllib.loads(managed))
        receipt = self.home / '.local/state/agent-env/environment.json'
        legacy = json.loads(receipt.read_text())
        legacy['preferences']['codex']['model_reasoning_effort'] = 'medium'
        receipt.write_text(json.dumps(legacy))

        for effort in ['low', 'xhigh']:
            with self.subTest(effort=effort):
                raw = f'# Local chat default\nmodel_reasoning_effort = "{effort}"\n' + managed
                config.write_text(raw)
                self.assertEqual(tomllib.loads(raw)['model_reasoning_effort'], effort)
                self.cli('doctor')
                result = self.cli('export-config', '--write')
                self.assertNotIn('model_reasoning_effort', result.stdout)
                captured = json.loads((self.repo / 'agents/preferences.json').read_text())
                self.assertNotIn('model_reasoning_effort', captured['codex'])
                self.cli('apply')
                self.assertEqual(config.read_text(), raw)
                self.assertNotIn('model_reasoning_effort', json.loads(receipt.read_text())['preferences']['codex'])

    def test_local_chat_defaults_cannot_be_added_to_portable_preferences(self):
        path = self.repo / 'agents/preferences.json'
        original = json.loads(path.read_text())
        for agent, key in [('codex', 'model'), ('codex', 'model_reasoning_effort'),
                           ('codex', 'service_tier'), ('claude', 'model')]:
            with self.subTest(agent=agent, key=key):
                values = {**original, agent: {**original[agent], key: 'local-choice'}}
                path.write_text(json.dumps(values))
                self.assertIn(f'Unsupported portable setting or type: {agent}.{key}',
                              self.cli('check', success=False).stderr)

    def test_export_never_includes_nonportable_values(self):
        self.cli('apply')
        path = self.home / '.claude/settings.json'
        values = json.loads(path.read_text())
        values.update({'theme': 'dark', 'env': {'TOKEN': 'do-not-export-this'}})
        path.write_text(json.dumps(values))
        result = self.cli('export-config', '--write')
        self.assertNotIn('do-not-export-this', result.stdout)
        self.assertNotIn('do-not-export-this', (self.repo / 'agents/preferences.json').read_text())

    def test_config_conflict_prevents_link_mutation(self):
        path = self.home / '.codex/config.toml'
        path.parent.mkdir()
        path.write_text('personality = "existing-preference"\n')
        self.cli('apply', success=False)
        self.assertFalse((self.home / '.agents').exists())
        self.assertFalse((self.home / '.local').exists())

    def test_cloud_profile_does_not_copy_desktop_settings_or_claude(self):
        self.cli('apply', '--profile', 'cloud')
        self.assertTrue((self.home / '.codex/AGENTS.md').is_symlink())
        self.assertFalse((self.home / '.codex/config.toml').exists())
        self.assertFalse((self.home / '.codex/browser').exists())
        self.assertFalse((self.home / '.claude').exists())
        self.assertFalse((self.home / '.agents/skills/beta').exists())
        self.cli('doctor')

    def test_fresh_browser_grants_are_local_only(self):
        profiles = json.loads((REPO / 'agents/profiles.json').read_text())
        self.assertEqual({name for name, p in profiles.items() if p.get('localBrowserCdp')}, {'mac', 'current'})
        browser = self.home / '.codex/browser/config.toml'
        self.assertIn('write: .codex/browser/config.toml', self.cli('apply', '--dry-run').stdout)
        self.assertFalse(browser.exists())
        self.cli('apply')
        expected = {f'{scheme}://{host}' for scheme in ('http', 'https')
                    for host in ('**.localhost', 'localhost:*', '*.localhost:*',
                                 '127.0.0.1', '127.0.0.1:*', '[::1]', '[::1]:*')}
        config = tomllib.loads(browser.read_text())
        self.assertEqual(set(config), {'full_cdp_access_enabled', 'full_cdp'})
        self.assertIs(config['full_cdp_access_enabled'], True)
        self.assertEqual(set(config['full_cdp']), {'allowed'})
        self.assertCountEqual(config['full_cdp']['allowed'], expected)
        self.assertNotIn('localhost', (self.home / '.codex/config.toml').read_text())
        self.assertIn('Already applied', self.cli('apply').stdout)

    def test_browser_merge_is_private_and_restorable(self):
        browser = self.home / '.codex/browser/config.toml'
        browser.parent.mkdir(parents=True)
        raw = ('# keep this\napproval_mode = "always_ask"\n[full_cdp]\n'
               'allowed = [\n "https://private.test",\n "http://localhost:*",\n]\n'
               'denied = ["http://localhost:9000"]\n[uploads]\nallowed = ["https://private.test"]\n')
        browser.write_text(raw)
        backup = self.cli('apply').stdout.split('Backup: ')[1].splitlines()[0]
        after = tomllib.loads(browser.read_text())
        self.assertIn('# keep this', browser.read_text())
        self.assertEqual(after['approval_mode'], 'always_ask')
        self.assertEqual(after['full_cdp']['denied'], ['http://localhost:9000'])
        self.assertEqual(after['uploads']['allowed'], ['https://private.test'])
        self.assertIn('https://private.test', after['full_cdp']['allowed'])
        self.assertEqual(after['full_cdp']['allowed'].count('http://localhost:*'), 1)
        self.assertNotIn('private.test', (self.home / '.local/state/agent-env/environment.json').read_text())
        self.assertNotIn('private.test', self.cli('export-config', '--write').stdout)
        self.assertNotIn('private.test', (self.repo / 'agents/preferences.json').read_text())
        self.cli('restore', '--backup', backup)
        self.assertEqual(browser.read_text(), raw)

    def test_browser_changes_need_explicit_adoption(self):
        browser = self.home / '.codex/browser/config.toml'
        browser.parent.mkdir(parents=True)
        browser.write_text('full_cdp_access_enabled = false\n')
        self.assertIn('--adopt', self.cli('apply', success=False).stderr)
        self.assertFalse((self.home / '.agents').exists())
        self.cli('apply', '--adopt')
        edited = browser.read_text().replace('https://localhost:*', 'https://local.test')
        browser.write_text(edited)
        self.assertIn('missing local grants', self.cli('doctor', success=False).stderr)
        self.assertIn('--adopt', self.cli('apply', success=False).stderr)
        self.assertEqual(browser.read_text(), edited)
        self.cli('apply', '--adopt')
        self.assertIn('https://local.test', browser.read_text())
        self.cli('doctor')

    def test_unexpected_browser_layout_aborts_before_writes(self):
        browser = self.home / '.codex/browser/config.toml'
        browser.parent.mkdir(parents=True)
        browser.write_text('[full_cdp]\nallowed = "unexpected"\n')
        self.assertIn('list of origins', self.cli('apply', '--adopt', success=False).stderr)
        self.assertFalse((self.home / '.agents').exists())

    def test_browser_merge_preserves_dotted_and_inline_permissions(self):
        module = load_module(self.repo / 'scripts/agent_env.py')
        for raw in ('full_cdp.denied = ["https://deny.test"]',
                    'full_cdp.allowed = []',
                    'full_cdp = { allowed = ["https://private.test"], denied = [] }',
                    'full_cdp = { denied = ["https://deny.test"] }',
                    '[full_cdp]',
                    '[uploads]\nallowed = []\n[full_cdp]\nallowed = [ # retained\n "https://private.test"\n]'):
            with self.subTest(raw=raw):
                expected = tomllib.loads(raw)
                expected['full_cdp_access_enabled'] = True
                expected['full_cdp'].setdefault('allowed', [])[:0] = module.LOCAL_CDP_ORIGINS
                result = module.patch_browser_toml(raw, module.LOCAL_CDP_ORIGINS)
                self.assertEqual(tomllib.loads(result), expected)
                if '# retained' in raw:
                    self.assertIn('# retained', result)

    def test_removed_switch_and_grants_stay_revoked_across_profiles(self):
        self.cli('apply')
        browser = self.home / '.codex/browser/config.toml'
        original = browser.read_text()
        for edited in (original.replace('full_cdp_access_enabled = true', ''),
                       original.replace('http://localhost:*', 'http://localhost:9876')):
            browser.write_text(edited)
            self.cli('apply', '--profile', 'cloud')
            self.cli('doctor')
            self.assertIn('--adopt', self.cli('apply', '--profile', 'mac', success=False).stderr)
            self.assertEqual(browser.read_text(), edited)
            self.cli('apply', '--profile', 'mac', '--adopt')

    def test_concurrent_browser_save_aborts_preflight(self):
        module = load_module(self.repo / 'scripts/agent_env.py')
        lib = module.engine(self.skills)
        browser = self.home / '.codex/browser/config.toml'
        browser.parent.mkdir(parents=True)
        write_plan = lib.write_plan

        def save_before_plan(home, relative, *args, **kwargs):
            if relative == module.BROWSER_CONFIG:
                browser.write_text('[full_cdp]\ndenied = ["https://deny.test"]\n')
            return write_plan(home, relative, *args, **kwargs)

        with mock.patch.object(lib, 'write_plan', save_before_plan):
            with self.assertRaisesRegex(lib.Conflict, 'changed during preflight'):
                module.settings_plan(lib, self.home, module.profiles()['mac'], {}, False)
        self.assertIn('deny.test', browser.read_text())

    def test_multiline_toml_and_unmanaged_tables_survive(self):
        module = load_module(self.repo / 'scripts/agent_env.py')
        raw = 'model = "old"\n[tui]\nstatus_line = [\n "one",\n "two"\n]\n[other]\ntext = """\na long string\nwith lines\n"""\n'
        result = module.patch_toml(raw, {'model': 'new', 'tui.status_line': ['new'], 'tui.animations': False})
        expected = tomllib.loads(raw)
        expected['model'] = 'new'
        expected['tui']['status_line'] = ['new']
        expected['tui']['animations'] = False
        self.assertEqual(tomllib.loads(result), expected)

    def test_nonportable_setting_cannot_be_added_to_source(self):
        path = self.repo / 'agents/preferences.json'
        path.write_text(json.dumps({'codex': {'mcp_servers.secret.http_headers': {'Authorization': 'secret'}}}))
        self.assertIn('Unsupported portable setting', self.cli('check', success=False).stderr)


class GitSyncTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name).resolve()
        self.module = load_module(REPO / 'scripts/agent_env.py')
        self.repos, self.writers = [], []
        for name in ['dotfiles', 'skills']:
            remote, writer, reader = self.root / (name + '.git'), self.root / (name + '-writer'), self.root / name
            remote.mkdir()
            git(remote, 'init', '--bare', '--initial-branch=main')
            git(self.root, 'clone', str(remote), str(writer))
            (writer / 'file.txt').write_text('baseline\n')
            git(writer, 'add', '.')
            git(writer, 'commit', '-m', 'Baseline')
            git(writer, 'push', '-u', 'origin', 'main')
            git(self.root, 'clone', str(remote), str(reader))
            self.repos.append(reader)
            self.writers.append(writer)

    def advance(self, index):
        writer = self.writers[index]
        (writer / 'remote.txt').write_text('new shared content\n')
        git(writer, 'add', '.')
        git(writer, 'commit', '-m', 'Shared change')
        git(writer, 'push')

    def test_fast_forwards_both_checkouts(self):
        for index in range(2):
            self.advance(index)
        self.module.pull(self.repos)
        for repo in self.repos:
            self.assertEqual((repo / 'remote.txt').read_text(), 'new shared content\n')

    def test_dirty_second_checkout_prevents_first_update(self):
        self.advance(0)
        before = git(self.repos[0], 'rev-parse', 'HEAD')
        (self.repos[1] / 'file.txt').write_text('local changes\n')
        with self.assertRaisesRegex(ValueError, 'Uncommitted changes'):
            self.module.pull(self.repos)
        self.assertEqual(git(self.repos[0], 'rev-parse', 'HEAD'), before)
        self.assertEqual((self.repos[1] / 'file.txt').read_text(), 'local changes\n')

    def test_agent_only_pull_does_not_initialize_editor_submodules(self):
        writer = self.writers[0]
        (writer / '.gitmodules').write_text('[submodule "editor"]\n\tpath = .vim/bundle/editor\n\turl = ' + str(self.root / 'unavailable.git') + '\n')
        git(writer, 'add', '.gitmodules')
        git(writer, 'update-index', '--add', '--cacheinfo', '160000', git(writer, 'rev-parse', 'HEAD'), '.vim/bundle/editor')
        git(writer, 'commit', '-m', 'Optional editor submodule')
        git(writer, 'push')
        self.module.pull(self.repos)
        self.assertFalse((self.repos[0] / '.vim/bundle/editor/.git').exists())

    def test_diverged_second_checkout_prevents_first_update(self):
        for index in range(2):
            self.advance(index)
        local = self.repos[1]
        (local / 'local.txt').write_text('Local commit\n')
        git(local, 'add', '.')
        git(local, 'commit', '-m', 'Local commit')
        before = [git(repo, 'rev-parse', 'HEAD') for repo in self.repos]
        with self.assertRaisesRegex(ValueError, 'Diverged checkout'):
            self.module.pull(self.repos)
        self.assertEqual([git(repo, 'rev-parse', 'HEAD') for repo in self.repos], before)


if __name__ == '__main__':
    unittest.main()
