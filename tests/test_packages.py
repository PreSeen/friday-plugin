"""The Friday packages: Friday brand, the CN MCP, skills only, no CoSens wording."""
import json
import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGINS = ROOT / 'plugins'
URL = 'https://friday-rsi-cn.stardust-ai.com/mcp'
SKILLS = ('document', 'recall', 'remember', 'workflow')


def text_files(base):
    return [p for p in base.rglob('*') if p.is_file() and p.suffix in ('.md', '.json')]


class FridayPackages(unittest.TestCase):
    def test_no_cosens_wording_or_us_urls(self):
        for base in (PLUGINS, ROOT / '.codebuddy-plugin', ROOT / 'source'):
            for path in text_files(base):
                body = path.read_text().lower()
                self.assertNotIn('cosens', body, path)
                self.assertNotIn('rsi.cosens.ai', body, path)

    def test_no_hooks(self):
        self.assertEqual([], [p for p in PLUGINS.rglob('*') if 'hook' in p.name.lower()])

    def test_all_skills_in_every_package(self):
        workbuddy = PLUGINS / 'workbuddy/friday/skills'
        self.assertEqual(sorted(SKILLS), sorted(p.name for p in workbuddy.iterdir()))
        # Doubao and Qwen Work install skills outside a plugin namespace, so the names carry friday-.
        for root in ('doubao/friday/skills', 'qwenwork/friday/skills'):
            expected = sorted(f'friday-{name}' for name in SKILLS)
            self.assertEqual(expected, sorted(p.name for p in (PLUGINS / root).iterdir()))
            for skill in (PLUGINS / root).iterdir():
                body = (skill / 'SKILL.md').read_text()
                self.assertIn(f'\nname: {skill.name}\n', body, skill)
                for name in SKILLS:
                    self.assertNotIn(f'`{name}` skill', body, skill)

    def test_mcp_points_to_cn(self):
        workbuddy = json.loads((PLUGINS / 'workbuddy/friday/.mcp.json').read_text())
        doubao = json.loads((PLUGINS / 'doubao/friday/mcp.json').read_text())
        qwen = json.loads((PLUGINS / 'qwenwork/friday/connector/.mcp.json').read_text())
        for config in (workbuddy, doubao):
            self.assertEqual(['Friday'], list(config['mcpServers']))
            self.assertEqual(URL, config['mcpServers']['Friday']['url'])
        # Qwen Work requires a lowercase server_key; it shows the connector name instead.
        self.assertEqual(['friday'], list(qwen['mcpServers']))
        self.assertEqual(URL, qwen['mcpServers']['friday']['url'])
        self.assertEqual('streamable-http', doubao['mcpServers']['Friday']['type'])
        self.assertEqual('oauth', qwen['mcpServers']['friday']['auth_type'])
        self.assertNotIn('headers', json.dumps([workbuddy, doubao, qwen]))

    def test_doubao_display_keys_match_mcp_servers(self):
        plugin = json.loads((PLUGINS / 'doubao/friday/plugin.json').read_text())
        mcp = json.loads((PLUGINS / 'doubao/friday/mcp.json').read_text())
        shown = plugin['extensions']['com.doubao']['mcpServers']
        self.assertEqual(set(mcp['mcpServers']), set(shown))
        data = (PLUGINS / 'doubao/friday' / plugin['extensions']['com.doubao']['icon']).read_bytes()
        self.assertEqual((512, 512), struct.unpack('>II', data[16:24]))
        self.assertLess(len(data), 500 * 1024)

    def test_qwen_connector_and_skills(self):
        info = json.loads((PLUGINS / 'qwenwork/friday/connector/connector.json').read_text())
        self.assertEqual('friday', info['server_key'])
        self.assertEqual('Friday', info['display_name'])
        for skill in (PLUGINS / 'qwenwork/friday/skills').iterdir():
            head = (skill / 'SKILL.md').read_text().split('---')[1]
            for key in ('name:', 'display_name:', 'author:', 'version:', 'initial_prompt:'):
                self.assertIn(key, head, skill)

    def test_workbuddy_catalog(self):
        catalog = json.loads((ROOT / '.codebuddy-plugin/marketplace.json').read_text())
        self.assertEqual(['friday'], [p['name'] for p in catalog['plugins']])
        self.assertTrue((ROOT / catalog['plugins'][0]['source'] / '.claude-plugin/plugin.json').exists())

    def test_skills_are_pinned(self):
        sha = (ROOT / 'source/skills.lock').read_text().strip()
        self.assertRegex(sha, r'^[0-9a-f]{40}$')


if __name__ == '__main__':
    unittest.main()
