import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ruamel.yaml import YAML

from ai_harness.skills import SkillSelection, SyncError, read_profile, sync_skill


class ProfileTests(unittest.TestCase):
    def test_profile_requires_a_public_url_a_relative_path_and_a_full_sha(self):
        with tempfile.TemporaryDirectory() as temp:
            profile = Path(temp) / "profile.toml"
            url, path, sha = "https://example.org/skills.git", "skills/selected", "A" * 40
            for bad_url, bad_path, bad_sha in (
                ("file:///tmp/source", path, sha),
                ("https://token@example.org/skills.git", path, sha),
                (url, "../selected", sha),
                (url, path, sha[:7]),
            ):
                with self.subTest(url=bad_url, path=bad_path, sha=bad_sha):
                    profile.write_text(
                        f'[[skills]]\nurl = "{bad_url}"\npath = "{bad_path}"\nsha = "{bad_sha}"\n'
                    )
                    with self.assertRaises(SyncError):
                        read_profile(profile)

            profile.write_text(f'[[skills]]\nurl = "{url}"\npath = "{path}"\nsha = "{sha}"\n')
            self.assertEqual(read_profile(profile), SkillSelection(url, path, sha.lower()))


class SyncTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.repo = self.root / "source"
        self.repo.mkdir()
        self.git("init", "--template=")
        self.selected = self.repo / "skills" / "selected"
        self.write("SKILL.md", "---\nname: selected\ndescription: Test skill.\n---\n\nPinned.\n")
        self.write("assets/template.bin", b"\x00\xff\r\n")
        self.write(".hidden", "A tracked dotfile.\n")
        self.write(".gitattributes", "assets/template.bin export-ignore\n")
        self.write("scripts/marker.sh", '#!/bin/sh\nprintf "ran\\n" > "$HOME/marker"\n')
        (self.selected / "scripts/marker.sh").chmod(0o755)
        self.write("agents/openai.yaml", "interface:\n  display_name: Fixture\n"
                   "policy:\n  allow_implicit_invocation: true\n")
        other = self.repo / "skills" / "other"
        other.mkdir()
        (other / "SKILL.md").write_text("---\nname: other\ndescription: Other skill.\n---\n")
        self.pinned = self.commit()

    def git(self, *args):
        env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        return subprocess.check_output(
            ["git", "-C", str(self.repo), "-c", "user.name=Fixture",
             "-c", "user.email=fixture@example.org", "-c", "commit.gpgsign=false", *args],
            env=env,
            stderr=subprocess.PIPE,
        ).decode().strip()

    def commit(self):
        self.git("add", "--all")
        self.git("commit", "-m", "Fixture revision")
        return self.git("rev-parse", "HEAD")

    def write(self, relative, content):
        path = self.selected / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content)

    def sync(self, home, *, sha=None, path="skills/selected"):
        # The local transport exercises real Git without adding file URLs to the CLI.
        with patch.dict(os.environ, HOME=str(home)):
            return sync_skill(SkillSelection(self.repo.as_uri(), path, sha or self.pinned), home)

    def test_pinned_skill_is_reproducible_and_does_not_run_scripts(self):
        self.write("assets/template.bin", b"new branch tip")
        self.commit()
        snapshots = []
        for home in (self.root / "home one", self.root / "nested" / "home two"):
            installed, sha = self.sync(home)
            self.assertEqual(sha, self.pinned)
            self.assertEqual(list(installed.parent.iterdir()), [installed])
            files = {
                str(file.relative_to(installed)): (file.read_bytes(), stat.S_IMODE(file.stat().st_mode))
                for file in installed.rglob("*") if file.is_file()
            }
            self.assertEqual(set(files), {
                "SKILL.md", "assets/template.bin", ".hidden", ".gitattributes",
                "scripts/marker.sh", "agents/openai.yaml",
            })
            self.assertEqual(files["assets/template.bin"], (b"\x00\xff\r\n", 0o644))
            self.assertEqual(files["scripts/marker.sh"][1], 0o755)
            self.assertIn(b"Pinned.", files["SKILL.md"][0])
            self.assertFalse((home / "marker").exists())
            metadata = YAML(typ="safe").load(files["agents/openai.yaml"][0])
            self.assertEqual(metadata["interface"]["display_name"], "Fixture")
            self.assertIs(metadata["policy"]["allow_implicit_invocation"], False)
            snapshots.append(files)
        self.assertEqual(*snapshots)

        subprocess.run(
            [str(installed / "scripts/marker.sh")],
            env={**os.environ, "HOME": str(home)},
            check=True,
        )
        self.assertEqual((home / "marker").read_text(), "ran\n")

    def test_adds_metadata_when_absent(self):
        (self.selected / "agents/openai.yaml").unlink()
        installed, _ = self.sync(self.root / "home", sha=self.commit())
        metadata = YAML(typ="safe").load((installed / "agents/openai.yaml").read_text())
        self.assertEqual(metadata, {"policy": {"allow_implicit_invocation": False}})

    def test_missing_commit_or_directory_leaves_no_installation(self):
        home = self.root / "home"
        for sha, path in (("f" * 40, "skills/selected"), (self.pinned, "skills/missing")):
            with self.subTest(sha=sha, path=path):
                with self.assertRaises(SyncError) as failure:
                    self.sync(home, sha=sha, path=path)
                self.assertIn(sha, str(failure.exception))
                self.assertIn(path, str(failure.exception))
                self.assertFalse((home / ".agents" / "skills").exists())

    def test_invalid_metadata_or_symlink_leaves_no_partial_skill(self):
        home = self.root / "home"
        self.write("agents/openai.yaml", "policy: [\n")
        with self.assertRaisesRegex(SyncError, "Invalid YAML"):
            self.sync(home, sha=self.commit())
        self.assertEqual(list((home / ".agents").iterdir()), [])

        (self.selected / "outside").symlink_to("../other")
        with self.assertRaisesRegex(SyncError, "Unsupported Git entry"):
            self.sync(home, sha=self.commit())
        self.assertEqual(list((home / ".agents").iterdir()), [])

    def test_occupied_path_is_preserved(self):
        home = self.root / "home"
        destination = home / ".agents" / "skills" / "selected"
        destination.mkdir(parents=True)
        existing = destination / "existing"
        existing.write_text("local")
        with self.assertRaisesRegex(SyncError, "already occupied"):
            self.sync(home)
        self.assertEqual(existing.read_text(), "local")

        existing.unlink()
        destination.rmdir()
        destination.symlink_to("missing")
        with self.assertRaisesRegex(SyncError, "already occupied"):
            self.sync(home)
        self.assertEqual(destination.readlink(), Path("missing"))
