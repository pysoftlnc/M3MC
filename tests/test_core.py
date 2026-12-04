"""Тесты чистого ядра лаунчера (без сети и без GUI)."""
import json
import os
import unittest

from m3mc.core.version import (
    collect_libraries,
    inherits_merge,
    maven_path,
    natives_classifier,
    required_java_major,
    rules_allow,
    substitute,
)
from m3mc.core.java import parse_java_version, pick_java
from m3mc.core import launch


class TestRules(unittest.TestCase):
    def test_no_rules_allows(self):
        self.assertTrue(rules_allow(None))

    def test_windows_allow(self):
        rules = [{"action": "allow", "os": {"name": "windows"}}]
        self.assertTrue(rules_allow(rules, os_name="windows"))

    def test_linux_only_denied_on_windows(self):
        rules = [{"action": "allow", "os": {"name": "linux"}}]
        self.assertFalse(rules_allow(rules, os_name="windows"))

    def test_allow_all_then_disallow_osx(self):
        rules = [
            {"action": "allow"},
            {"action": "disallow", "os": {"name": "osx"}},
        ]
        self.assertTrue(rules_allow(rules, os_name="windows"))
        self.assertFalse(rules_allow(rules, os_name="osx"))

    def test_arch_rule(self):
        rules = [{"action": "allow", "os": {"name": "windows", "arch": "x86"}}]
        self.assertFalse(rules_allow(rules, os_name="windows", os_arch="x86_64"))
        self.assertTrue(rules_allow(rules, os_name="windows", os_arch="x86"))

    def test_last_matching_rule_wins(self):
        rules = [{"action": "allow"}, {"action": "disallow"}]
        self.assertFalse(rules_allow(rules, os_name="windows"))

    def test_features_rule(self):
        rules = [{"action": "allow", "features": {"is_demo_user": True}}]
        self.assertFalse(rules_allow(rules, features={}))
        self.assertTrue(rules_allow(rules, features={"is_demo_user": True}))

    def test_disallow_features_rule(self):
        rules = [{"action": "allow"}, {"action": "disallow", "features": {"has_quick_plays_support": True}}]
        self.assertTrue(rules_allow(rules, features={}))
        self.assertFalse(rules_allow(rules, features={"has_quick_plays_support": True}))


class TestSubstitute(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(
            substitute("-Djava.library.path=${natives_directory}", {"natives_directory": "N"}),
            "-Djava.library.path=N",
        )

    def test_unknown_kept(self):
        self.assertEqual(substitute("${a}-${b}", {"a": "1"}), "1-${b}")

    def test_no_placeholders(self):
        self.assertEqual(substitute("plain", {"a": "1"}), "plain")


class TestClasspath(unittest.TestCase):
    def test_maven_path(self):
        self.assertEqual(
            maven_path("org.lwjgl:lwjgl:3.3.1"),
            "org/lwjgl/lwjgl/3.3.1/lwjgl-3.3.1.jar",
        )
        self.assertEqual(
            maven_path("org.lwjgl:lwjgl:3.3.1:natives-windows"),
            "org/lwjgl/lwjgl/3.3.1/lwjgl-3.3.1-natives-windows.jar",
        )

    def test_natives_classifier(self):
        lib = {"name": "x:y:1", "natives": {"windows": "natives-windows-${arch}"}}
        self.assertEqual(natives_classifier(lib, "windows", "x86_64"), "natives-windows-64")
        self.assertEqual(natives_classifier(lib, "windows", "x86"), "natives-windows-32")
        self.assertIsNone(natives_classifier(lib, "linux", "x86_64"))

    def test_collect(self):
        meta = {
            "libraries": [
                {"name": "a:b:1", "downloads": {"artifact": {"path": "a/b/1/b-1.jar"}}},
                {"name": "c:d:2", "rules": [{"action": "allow", "os": {"name": "linux"}}],
                 "downloads": {"artifact": {"path": "c/d/2/d-2.jar"}}},
                {
                    "name": "org.lwjgl:lwjgl:2.9.4",
                    "natives": {"windows": "natives-windows"},
                    "downloads": {
                        "artifact": {"path": "org/lwjgl/lwjgl/2.9.4/lwjgl-2.9.4.jar"},
                        "classifiers": {"natives-windows": {"path": "org/lwjgl/lwjgl/2.9.4/lwjgl-2.9.4-natives-windows.jar"}},
                    },
                    "extract": {"exclude": ["META-INF/"]},
                },
            ]
        }
        cp, natives = collect_libraries(meta, "/libs", os_name="windows")
        self.assertEqual(
            [str(p).replace("\\", "/") for p in cp],
            ["/libs/a/b/1/b-1.jar", "/libs/org/lwjgl/lwjgl/2.9.4/lwjgl-2.9.4.jar"],
        )
        self.assertEqual(len(natives), 1)
        self.assertEqual(natives[0]["classifier"], "natives-windows")
        self.assertEqual(str(natives[0]["path"]).replace("\\", "/"),
                         "/libs/org/lwjgl/lwjgl/2.9.4/lwjgl-2.9.4-natives-windows.jar")
        self.assertEqual(natives[0]["exclude"], ["META-INF/"])


class TestInherits(unittest.TestCase):
    def test_merge(self):
        parent = {"id": "p", "mainClass": "A", "libraries": [{"name": "a:b:1"}],
                  "arguments": {"game": ["--x"], "jvm": ["-Xmx1G"]}, "type": "release"}
        child = {"id": "c", "mainClass": "B", "libraries": [{"name": "c:d:2"}],
                 "arguments": {"game": ["--y"]}, "inheritsFrom": "p"}
        out = inherits_merge(parent, child)
        self.assertEqual(out["id"], "c")
        self.assertEqual(out["mainClass"], "B")
        self.assertEqual([lib["name"] for lib in out["libraries"]], ["a:b:1", "c:d:2"])
        self.assertEqual(out["arguments"]["jvm"], ["-Xmx1G"])
        self.assertEqual(out["arguments"]["game"], ["--x", "--y"])

    def test_natives_do_not_shadow_main_jar(self):
        # реальный случай: LWJGL приходит и основным jar, и с блоком natives
        lwjgl = {"name": "org.lwjgl:lwjgl:3.3.1",
                 "downloads": {"artifact": {"path": "org/lwjgl/lwjgl/3.3.1/lwjgl-3.3.1.jar"}}}
        lwjgl_native = {"name": "org.lwjgl:lwjgl:3.3.1",
                        "natives": {"windows": "natives-windows"}}
        out = inherits_merge({"id": "p", "libraries": [lwjgl]},
                            {"id": "c", "libraries": [lwjgl_native], "inheritsFrom": "p"})
        self.assertIn("artifact", out["libraries"][0].get("downloads", {}))
        self.assertEqual(len(out["libraries"]), 2)

    def test_legacy_args_survive(self):
        parent = {"id": "p", "minecraftArguments": "--username ${auth_player_name}"}
        child = {"id": "c", "inheritsFrom": "p"}
        out = inherits_merge(parent, child)
        self.assertEqual(out["minecraftArguments"], "--username ${auth_player_name}")


class TestJavaMajor(unittest.TestCase):
    def test_default(self):
        self.assertEqual(required_java_major({}), 8)

    def test_explicit(self):
        self.assertEqual(required_java_major({"javaVersion": {"majorVersion": 21}}), 21)

    def test_parse(self):
        self.assertEqual(parse_java_version('openjdk version "21.0.10" 2026-01-20 LTS'), 21)
        self.assertEqual(parse_java_version('java version "1.8.0_491"'), 8)
        self.assertEqual(parse_java_version('openjdk version "17"'), 17)
        self.assertEqual(parse_java_version('openjdk version "1.8.0_491"'), 8)
        self.assertIsNone(parse_java_version("garbage"))

    def test_pick_java(self):
        installs = [
            {"name": "jre8", "path": "C:/j8/bin/java.exe", "major": 8},
            {"name": "jdk21", "path": "C:/j21/bin/java.exe", "major": 21},
            {"name": "jdk17", "path": "C:/j17/bin/java.exe", "major": 17},
        ]
        self.assertEqual(pick_java(installs, 17)["name"], "jdk17")
        self.assertEqual(pick_java(installs, 21)["name"], "jdk21")
        self.assertEqual(pick_java(installs, 8)["name"], "jre8")
        self.assertIsNone(pick_java(installs, 25))
        self.assertEqual(
            pick_java(installs, 8, override="C:/j21/bin/java.exe")["name"], "jdk21"
        )


class TestCommand(unittest.TestCase):
    def setUp(self):
        self.meta = {
            "id": "1.20.1",
            "type": "release",
            "mainClass": "net.minecraft.client.main.Main",
            "assetIndex": {"id": "5"},
            "assets": "5",
            "javaVersion": {"majorVersion": 17},
            "libraries": [
                {"name": "org.lwjgl:lwjgl:3.3.1",
                 "downloads": {"artifact": {"path": "org/lwjgl/lwjgl/3.3.1/lwjgl-3.3.1.jar"}}},
            ],
            "arguments": {
                "jvm": [
                    "-Djava.library.path=${natives_directory}",
                    "-Dminecraft.launcher.brand=${launcher_name}",
                    "-cp", "${classpath}",
                    {"rules": [{"action": "allow", "os": {"name": "osx"}}], "value": "-XstartOnFirstThread"},
                ],
                "game": [
                    "--username", "${auth_player_name}",
                    "--version", "${version_name}",
                    "--gameDir", "${game_directory}",
                    "--assetsDir", "${assets_root}",
                    "--assetIndex", "${assets_index_name}",
                    "--uuid", "${auth_uuid}",
                    "--accessToken", "${auth_access_token}",
                    {"rules": [{"action": "allow", "features": {"is_demo_user": True}}], "value": "--demo"},
                ],
            },
        }

    def test_build_command(self):
        cmd = launch.build_command(
            self.meta,
            java="C:/java/bin/java.exe",
            classpath=["libs/a.jar", "libs/b.jar"],
            natives_dir="C:/n",
            game_dir="C:/g",
            assets_dir="C:/a",
            player="Steve",
            uuid="00000000000000000000000000000001",
            ram_mb=4096,
        )
        self.assertEqual(cmd[0], "C:/java/bin/java.exe")
        self.assertIn("-Xmx4096M", cmd)
        self.assertIn("-Djava.library.path=C:/n", cmd)
        self.assertIn("-Dminecraft.launcher.brand=M3MC", cmd)
        self.assertNotIn("-XstartOnFirstThread", cmd)
        self.assertNotIn("--demo", cmd)
        joined = " ".join(cmd)
        self.assertIn(f"-cp libs/a.jar{os.pathsep}libs/b.jar", joined)
        self.assertIn("net.minecraft.client.main.Main", cmd)
        self.assertIn("Steve", cmd)
        self.assertIn("--version 1.20.1", joined)
        self.assertIn("--assetIndex 5", joined)

    def test_legacy_arguments(self):
        meta = {"id": "1.7.10", "mainClass": "Main",
                "minecraftArguments": "--username ${auth_player_name} --session ${auth_session}"}
        cmd = launch.build_command(meta, java="java", classpath=["a.jar"], natives_dir="n",
                                   game_dir="g", assets_dir="a", player="Notch",
                                   uuid="u", ram_mb=1024)
        self.assertIn("Notch", cmd)
        self.assertIn("-cp a.jar", " ".join(cmd))


class TestAssets(unittest.TestCase):
    def test_asset_object_url_and_path(self):
        url, rel = launch.asset_url("abc123")
        self.assertEqual(url, "https://resources.download.minecraft.net/ab/abc123")
        self.assertEqual(rel.replace("\\", "/"), "ab/abc123")

class TestLogConfig(unittest.TestCase):
    def test_log_config_is_file_uri(self):
        """log4j 2 ждёт URL: обычный путь C:\\... ломается."""
        import tempfile
        version = {
            "id": "t", "mainClass": "Main",
            "arguments": {"jvm": [], "game": []},
            "libraries": [], "assetIndex": {"id": "x"}, "assets": "x",
            "downloads": {"client": {}},
        }
        cfg = os.path.join(tempfile.gettempdir(), "client.xml")
        cmd = launch.build_command(
            version, java="java", classpath=[], natives_dir="n",
            game_dir=tempfile.gettempdir(), assets_dir=tempfile.gettempdir(),
            player="p", uuid="u", ram_mb=1024, log_config=cfg)
        joined = [a for a in cmd if a.startswith("-Dlog4j.configurationFile=")]
        self.assertTrue(joined)
        self.assertTrue(joined[0].startswith("-Dlog4j.configurationFile=file://"))


if __name__ == "__main__":
    unittest.main()
