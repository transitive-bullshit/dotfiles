"""Exercise the real personal profile against the checkout used by CI."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
SKILLS = Path(os.environ.get('AGENT_SKILLS_REPO', REPO.parent / 'skills')).resolve()


class CloudBootstrapTests(unittest.TestCase):
    def test_personal_cloud(self):
        profiles = json.loads((REPO / 'agents/profiles.json').read_text())
        self.assertEqual(profiles['cloud-current']['skills'], profiles['current']['skills'])
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            config = home / '.codex/config.toml'
            config.parent.mkdir()
            config.write_text('# managed by host\n')
            command = [REPO / 'scripts/cloud-bootstrap.sh', '--skills-repo', SKILLS, '--target-home', home]
            def run(*args):
                return subprocess.run(args, cwd=home, check=True, capture_output=True, text=True)
            run(*command, '--dry-run')
            self.assertFalse((home / '.agents').exists())
            run(*command)
            run(*command)
            run(home / '.local/bin/agent-env', 'doctor', '--target-home', home)
            self.assertEqual(config.read_text(), '# managed by host\n')
            self.assertFalse((home / '.claude').exists())
            self.assertEqual((home / '.codex/AGENTS.md').resolve(), REPO / 'agents/codex/AGENTS.md')
            for name in ['research', 'birdclaw', 'xurl', 'midjourney-images', 'write-like-me']:
                self.assertTrue((home / '.agents/skills' / name / 'SKILL.md').is_file())
