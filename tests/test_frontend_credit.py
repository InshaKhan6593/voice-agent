from pathlib import Path
import unittest


class FrontendCreditTests(unittest.TestCase):
    def test_credit_identifies_the_demo_developer(self):
        page = (Path(__file__).parents[1] / "static" / "index.html").read_text(
            encoding="utf-8"
        )

        self.assertIn('class="credit"', page)
        self.assertIn("Developed by Insha Khan", page)

    def test_redesigned_interface_keeps_the_voice_transport_hooks(self):
        page = (Path(__file__).parents[1] / "static" / "index.html").read_text(
            encoding="utf-8"
        )

        self.assertIn('class="app-shell"', page)
        self.assertIn('id="talk"', page)
        self.assertIn('id="talk-label"', page)
        self.assertIn('id="status"', page)
        self.assertIn('aria-live="polite"', page)

    def test_script_updates_only_the_talk_label(self):
        script = (Path(__file__).parents[1] / "static" / "app.js").read_text(
            encoding="utf-8"
        )

        self.assertIn('getElementById("talk-label")', script)
        self.assertIn("talkLabel.textContent", script)

    def test_frontend_accepts_a_separate_backend_origin(self):
        script = (Path(__file__).parents[1] / "static" / "app.js").read_text(
            encoding="utf-8"
        )

        self.assertIn("VOICE_AGENT_ORIGIN", script)
        self.assertIn("new URL", script)

    def test_deployment_manifests_keep_frontend_and_backend_separate(self):
        root = Path(__file__).parents[1]

        self.assertIn('publish = "static"', (root / "netlify.toml").read_text())
        self.assertIn("uvicorn app.main:app", (root / "Procfile").read_text())


if __name__ == "__main__":
    unittest.main()
