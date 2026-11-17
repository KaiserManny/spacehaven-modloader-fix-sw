from pathlib import Path
import json
import os
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from ui import launch_config, paths
from ui.database import ASPECTJ_JAR, ASPECTJ_WEAVER_JAR, DISABLED_MARKER, ModDatabase, resolve_config_path
from ui.gameinfo import GameInfo


class LaunchClasspathTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve() / "steamapps/common/Space Haven"
        self.root.mkdir(parents=True)
        self.exe = self.root / "spacehaven.exe"
        self.jar = self.exe.with_suffix(".jar")
        self.main = "game.Main"
        with ZipFile(self.jar, "w") as jar:
            jar.writestr("version.txt", "1.0.4")
            jar.writestr("META-INF/MANIFEST.MF", f"Main-Class: {self.main}\n")
            jar.writestr("game/Main.class", b"test")
        self.local = self.root / "mods"
        self.workshop = self.root.parents[1] / "workshop/content/979110"
        self.local_jar = self.make_mod(self.local / "Local")
        self.workshop_jar = self.make_mod(self.workshop / "123")
        self.external_jar = self.make_mod(self.root.parent / "Other Space Haven/mods/Residual")
        self.config = self.root / "config.json"
        self.config.write_text(json.dumps({
            "mainClass": "foreign.HiddenMain",
            "classPath": [str(self.external_jar), str(self.local_jar), "spacehaven.jar"],
            "vmArgs": ["-Xmx4G", "--add-opens java.base/java.lang=ALL-UNNAMED",
                       "-XstartOnFirstThread", "-javaagent:external.jar", "@external.args"],
        }), encoding="utf-8")
        self.original_config = self.config.read_bytes()
        self.database = ModDatabase([str(self.local), paths.resolve_workshop_path(self.exe)], GameInfo(str(self.jar)))
        self.database.locateMods()

    def make_mod(self, root, manifest=None):
        root.mkdir(parents=True, exist_ok=True)
        (root / "info.xml").write_text("<mod><name>Audit</name><version>1</version></mod>", encoding="utf-8")
        path = root / "mod.jar"
        with ZipFile(path, "w") as jar:
            jar.writestr("test.class", b"fixture")
            if manifest:
                jar.writestr("META-INF/MANIFEST.MF", manifest)
        return path

    def build(self, mods, major=8):
        lines = []
        command, env = launch_config.build(self.exe, self.jar, mods, "java", major, lines.append)
        self.assertEqual(self.original_config, self.config.read_bytes())
        return command, command[-2].split(os.pathsep), env, lines

    def test_clean_drops_residual_game_and_environment_entries(self):
        with patch.dict(os.environ, {"JAVA_TOOL_OPTIONS": "-javaagent:unexpected.jar", "_JAVA_OPTIONS": "-Xmx1G"}):
            command, cp, env, lines = self.build([])
        self.assertEqual([str(self.jar)], cp)
        self.assertEqual(self.main, command[-1])
        self.assertIn("-Xmx4G", command)
        self.assertFalse(any(item.startswith(("-javaagent", "@", "--add-opens")) for item in command))
        self.assertNotIn("JAVA_TOOL_OPTIONS", env)
        self.assertNotIn("_JAVA_OPTIONS", env)
        self.assertTrue(any("Other Space Haven" in line for line in lines))

    def test_local_and_workshop_mods_use_game_config(self):
        self.assertEqual(Path(resolve_config_path(self.database.gameInfo)), self.config)
        for jar in (self.local_jar, self.workshop_jar):
            with self.subTest(jar=jar):
                mod = self.database.getMod(str(jar.parent))
                self.assertEqual(Path(mod.configPath), self.config)
                self.assertEqual(mod.classPathName, jar.as_posix())
                (jar.parent / "config.json").write_text('{"vmArgs":["-Xmx1G"]}', encoding="utf-8")
                command, cp, _, _ = self.build([mod])
                self.assertIn("-Xmx4G", command)
                self.assertNotIn("-Xmx1G", command)
                self.assertEqual(cp[2:], [str(jar), str(self.jar)])

    def test_enable_is_idempotent(self):
        mod = self.database.getMod(str(self.workshop_jar.parent))
        mod.disable()
        mod.enable()
        mod.enable()
        self.assertTrue(mod.enabled)
        self.assertFalse((self.workshop_jar.parent / DISABLED_MARKER).exists())
        command, cp, _, _ = self.build(self.database.getActiveMods())
        self.assertEqual([Path(path).name for path in cp[:2]], [ASPECTJ_WEAVER_JAR, ASPECTJ_JAR])
        self.assertEqual(cp.count(str(self.workshop_jar)), 1)
        self.assertEqual([arg for arg in command if arg.startswith("-javaagent:")], ["-javaagent:" + cp[0]])

    def test_enabled_jar_order_before_spacehaven(self):
        self.database.mods.reverse()
        self.assertTrue(self.database.save_load_order())
        self.database.locateMods()
        _, cp, _, _ = self.build(self.database.getActiveMods())
        self.assertEqual(cp[2:], [str(self.workshop_jar), str(self.local_jar), str(self.jar)])

    def test_disable_removes_only_this_mod_jar(self):
        self.assertTrue(self.database.getMod(str(self.local_jar.parent)).disable())
        self.assertTrue((self.local_jar.parent / DISABLED_MARKER).is_file())
        self.database.locateMods()
        _, cp, _, _ = self.build(self.database.getActiveMods())
        self.assertEqual(cp[2:], [str(self.workshop_jar), str(self.jar)])

    def test_disable_cleans_classpath_when_marker_write_fails(self):
        mod = self.database.getMod(str(self.local_jar.parent))
        with patch("builtins.open", side_effect=PermissionError("read-only mod folder")):
            self.assertFalse(mod.disable())
        self.assertFalse(mod.enabled)
        self.assertFalse((self.local_jar.parent / DISABLED_MARKER).exists())
        _, cp, _, _ = self.build(self.database.getActiveMods())
        self.assertEqual(cp[2:], [str(self.workshop_jar), str(self.jar)])

    def test_disable_does_not_crash_without_config(self):
        self.config.unlink()
        self.database.getMod(str(self.workshop_jar.parent)).disable()
        self.assertTrue((self.workshop_jar.parent / DISABLED_MARKER).is_file())
        self.database.locateMods()
        command, _ = launch_config.build(self.exe, self.jar, self.database.getActiveMods(), "java", 8)
        self.assertEqual(command[-2].split(os.pathsep)[2:], [str(self.local_jar), str(self.jar)])
        self.assertFalse(self.config.exists())

    def test_stale_and_unknown_jars_are_excluded_without_editing_config(self):
        self.database.getMod(str(self.workshop_jar.parent)).disable()
        excluded = [self.local / "Missing/old.jar", self.workshop / "999/old.jar",
                    self.workshop_jar, self.external_jar]
        settings = {
            "classPath": [ASPECTJ_WEAVER_JAR, ASPECTJ_WEAVER_JAR, ASPECTJ_JAR,
                          str(self.local_jar), *map(str, excluded), "spacehaven.jar"],
            "vmArgs": ["-javaagent:./" + ASPECTJ_WEAVER_JAR] * 2,
        }
        self.config.write_text(json.dumps(settings), encoding="utf-8")
        self.original_config = self.config.read_bytes()
        command, cp, _, report = self.build(self.database.getActiveMods())
        self.assertEqual(cp[2:], [str(self.local_jar), str(self.jar)])
        self.assertEqual([arg for arg in command if arg.startswith("-javaagent:")], ["-javaagent:" + cp[0]])
        for jar in excluded:
            self.assertIn(f"Excluded configured classpath entry: {str(jar)!r}", report)

    def test_mod_manifest_external_dependency_rejected(self):
        self.make_mod(self.local_jar.parent, "Class-Path: https://example.test/hidden.jar\n")
        with self.assertRaisesRegex(RuntimeError, "External manifest dependency"):
            self.build(self.database.getActiveMods())

    def test_manifest_dependency_with_spaces_in_same_mod(self):
        self.make_mod(self.local_jar.parent, "Class-Path: libs/my%20library.jar\n")
        dependency = self.local_jar.parent / "libs/my library.jar"
        dependency.parent.mkdir()
        with ZipFile(dependency, "w") as jar:
            jar.writestr("helper.class", b"fixture")
        _, cp, _, _ = self.build(self.database.getActiveMods())
        self.assertIn(str(dependency), cp)
