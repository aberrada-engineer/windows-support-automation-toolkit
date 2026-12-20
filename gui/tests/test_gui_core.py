"""Tests unitaires stdlib de gui/catalog.py, gui/runner.py et packaging."""

from __future__ import annotations

import ast
import py_compile
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from gui.catalog import ACTIONS, EXCLUDED_LAUNCHERS, filter_actions, get_action, validate_catalog
from gui.runner import (
    ScriptRunner,
    build_command,
    build_launcher_env,
    decode_ps_line,
    get_toolkit_dir,
    is_interactive_run,
    list_reports,
    needs_strong_confirm,
    safe_output_root,
)


def _extract_ps_params(script_path: Path) -> set[str]:
    """Extrait les noms de paramètres déclarés dans le bloc param(...) racine."""
    text = script_path.read_text(encoding="utf-8-sig", errors="ignore")
    match = re.search(r"^\s*param\s*\(", text, re.M | re.I)
    if not match:
        return set()
    start = match.end() - 1
    depth = 0
    in_str: str | None = None
    i = start
    block = ""
    while i < len(text):
        ch = text[i]
        if in_str:
            if ch == in_str and text[i - 1] != "`":
                in_str = None
        else:
            if ch in ('"', "'"):
                in_str = ch
            elif ch == "#":
                nl = text.find("\n", i)
                i = len(text) if nl == -1 else nl
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    block = text[start + 1 : i]
                    break
        i += 1
    # Capture chaque déclaration de paramètre $Nom (hors expressions $= et variables internes de défaut).
    names: set[str] = set()
    for line in block.splitlines():
        ls = line.strip()
        if not ls or ls.startswith("#"):
            continue
        m = re.search(
            r"(?:\[(?:switch|string(?:\[\])?|int|bool|double|PSCredential|ValidateSet[^\]]*|Parameter[^\]]*)\]\s*)+\$(\w+)",
            ls,
            re.I,
        )
        if m:
            names.add(m.group(1).lower())
        elif ls.startswith("$"):
            m2 = re.match(r"^\$(\w+)", ls)
            if m2:
                names.add(m2.group(1).lower())
    return names


class TestGUICore(unittest.TestCase):
    def test_all_42_disk_scripts_covered(self) -> None:
        errors = validate_catalog(REPO_ROOT)
        self.assertEqual(errors, [], msg="\n".join(errors))
        self.assertEqual(len(ACTIONS), 42)

    def test_all_catalog_flags_exist_in_ps1(self) -> None:
        missing: list[str] = []
        for action in ACTIONS:
            ps_path = REPO_ROOT / action["script"]
            declared = _extract_ps_params(ps_path)
            for arg in action.get("default_args") or []:
                if str(arg).startswith("-"):
                    name = str(arg).lstrip("-").split(":", 1)[0].lower()
                    if name not in declared:
                        missing.append(f"{action['script']}: default_arg {arg} absent")
            for spec in action.get("params") or []:
                if spec["name"].lower() not in declared:
                    missing.append(f"{action['script']}: param {spec['name']} absent")
                if spec["flag"].lstrip("-").lower() != spec["name"].lower():
                    missing.append(f"{action['script']}: mismatch flag {spec['flag']} vs {spec['name']}")
            out_flag = action.get("output_path_flag")
            if out_flag and out_flag.lstrip("-").lower() not in declared:
                missing.append(f"{action['script']}: output_path_flag {out_flag} absent")
        self.assertEqual(missing, [], msg="\n".join(missing))

    def test_requires_admin_scripts_marked_admin(self) -> None:
        unmarked: list[str] = []
        for action in ACTIONS:
            text = (REPO_ROOT / action["script"]).read_text(encoding="utf-8-sig", errors="ignore")
            requires_admin = bool(re.search(r"#Requires\s+-RunAsAdministrator", text, re.I))
            if requires_admin and not action.get("admin"):
                unmarked.append(action["script"])
        self.assertEqual(unmarked, [], msg=f"Scripts sans badge admin: {unmarked}")

    def test_build_command_uses_file_and_blocks_injection(self) -> None:
        action = get_action("incident_analysis")
        self.assertIsNotNone(action)
        assert action is not None

        payload = "PC01'; calc.exe; '$(whoami)"
        cmd = build_command(
            action,
            REPO_ROOT,
            params={"ComputerName": payload, "Simulation": True, "OpenReport": False},
            ps_shell="pwsh",
        )
        self.assertIn("-File", cmd)
        self.assertNotIn("-Command", cmd)
        self.assertNotIn("-EncodedCommand", cmd)
        self.assertIn("-NonInteractive", cmd)
        idx = cmd.index("-ComputerName")
        self.assertEqual(cmd[idx + 1], payload)

        with self.assertRaises(ValueError):
            build_command(action, REPO_ROOT, params={"ComputerName": "PC01\nwhoami"})
        with self.assertRaises(ValueError):
            build_command(action, REPO_ROOT, params={"ComputerName": "PC01\x00evil"})

        bad_action = dict(action, script="../evil.ps1")
        with self.assertRaises(ValueError):
            build_command(bad_action, REPO_ROOT)

    def test_no_launcher_or_installer_scripts_included(self) -> None:
        scripts = {action["script"] for action in ACTIONS}
        self.assertTrue(scripts.isdisjoint(EXCLUDED_LAUNCHERS))
        for forbidden in ("ESN-Console.ps1", "ESN-GUI.ps1", "Install-ESNToolkit.ps1"):
            self.assertNotIn(forbidden, scripts)

    def test_all_actions_have_valid_mode(self) -> None:
        for action in ACTIONS:
            self.assertIn(action.get("mode"), ("readonly", "modify"), msg=action["id"])
        readonly = filter_actions(mode="readonly")
        modify = filter_actions(mode="modify")
        self.assertEqual(len(readonly) + len(modify), 42)
        self.assertEqual(len(readonly), 23)
        self.assertEqual(len(modify), 19)

    def test_read_host_scripts_launch_interactive_when_needed(self) -> None:
        full_mig = get_action("full_station_migration")
        mig = get_action("migration_cli")
        offboard = get_action("user_offboarding")
        assert full_mig is not None and mig is not None and offboard is not None

        self.assertTrue(is_interactive_run(full_mig))
        cmd_full = build_command(full_mig, REPO_ROOT, ps_shell="powershell")
        self.assertIn("-File", cmd_full)
        self.assertNotIn("-NonInteractive", cmd_full)
        self.assertIn("-NoExit", cmd_full)
        self.assertLess(cmd_full.index("-NoExit"), cmd_full.index("-File"))

        # Invoke-Migration Restore sans BackupDir → console interactive visible
        self.assertTrue(is_interactive_run(mig, {"Action": "Restore", "BackupDir": ""}))
        cmd_mig_int = build_command(
            mig, REPO_ROOT, params={"Action": "Restore", "BackupDir": ""}, ps_shell="powershell"
        )
        self.assertNotIn("-NonInteractive", cmd_mig_int)
        # Invoke-Migration Restore avec BackupDir → non interactif
        self.assertFalse(
            is_interactive_run(mig, {"Action": "Restore", "BackupDir": r"C:\Backups\jdupont"})
        )
        cmd_mig_ni = build_command(
            mig,
            REPO_ROOT,
            params={"Action": "Restore", "BackupDir": r"C:\Backups\jdupont"},
            ps_shell="powershell",
        )
        self.assertIn("-NonInteractive", cmd_mig_ni)
        self.assertNotIn("-NoExit", cmd_mig_ni)
        self.assertIn("-BackupDir", cmd_mig_ni)

        # Invoke-UserOffboarding sans Simulation ni Force → console interactive visible
        self.assertTrue(is_interactive_run(offboard, {"Simulation": False, "Force": False}))
        self.assertFalse(is_interactive_run(offboard, {"Simulation": True, "Force": False}))
        self.assertFalse(is_interactive_run(offboard, {"Simulation": False, "Force": True}))

    def test_incident_analysis_autofix_needs_strong_confirm_and_force(self) -> None:
        action = get_action("incident_analysis")
        assert action is not None
        self.assertTrue(needs_strong_confirm(action, {"AutoFix": True, "Simulation": False}))
        self.assertTrue(needs_strong_confirm(action, {"Fix": "DNS,TempFiles", "Simulation": False}))
        self.assertFalse(needs_strong_confirm(action, {"AutoFix": True, "Simulation": True}))
        self.assertFalse(needs_strong_confirm(action, {"AutoFix": False, "Fix": "", "Simulation": False}))
        self.assertFalse(needs_strong_confirm(get_action("fleet_discovery"), {"AutoFix": True}))

        # Sans confirmation GUI (-Force absent) : console visible plutôt qu'un Read-Host qui plante.
        risky = {"AutoFix": True, "Simulation": False}
        self.assertTrue(is_interactive_run(action, risky))
        # Après confirmation GUI : -Force transmis, exécution capturée non interactive.
        confirmed = dict(risky, Force=True)
        self.assertFalse(is_interactive_run(action, confirmed))
        cmd = build_command(action, REPO_ROOT, params=confirmed, ps_shell="powershell")
        self.assertIn("-Force", cmd)
        self.assertIn("-AutoFix", cmd)
        self.assertIn("-NonInteractive", cmd)
        # Par défaut (Simulation cochée) : jamais de -Force.
        self.assertNotIn("-Force", build_command(action, REPO_ROOT, ps_shell="powershell"))

    def test_incident_analysis_splits_comma_lists(self) -> None:
        text = (REPO_ROOT / "Invoke-IncidentAnalysis.ps1").read_text(encoding="utf-8-sig")
        self.assertRegex(text, r"\$Modules = @\(\$Modules -split ','")
        self.assertRegex(text, r"\$Fix = @\(\$Fix -split ','")

    def test_frozen_exe_ignores_toolkit_override(self) -> None:
        with tempfile.TemporaryDirectory() as meipass, tempfile.TemporaryDirectory() as evil:
            with mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(
                sys, "_MEIPASS", meipass, create=True
            ):
                self.assertEqual(get_toolkit_dir(evil), Path(meipass) / "toolkit")
        with tempfile.TemporaryDirectory() as dev_override:
            self.assertEqual(get_toolkit_dir(dev_override), Path(dev_override).resolve())

    def test_output_path_injected_for_psscriptroot_scripts(self) -> None:
        with tempfile.TemporaryDirectory() as out:
            for aid in ("ad_threat_hunter", "nutanix_prism_health_ai"):
                action = get_action(aid)
                assert action is not None
                cmd = build_command(action, REPO_ROOT, ps_shell="powershell", output_root=Path(out))
                self.assertIn("-InputFormat", cmd)
                self.assertEqual(cmd[cmd.index("-InputFormat") + 1], "None")
                self.assertTrue(cmd[-1].endswith("ps_launcher.ps1"))
                env = build_launcher_env(action, REPO_ROOT, output_root=Path(out))
                import json

                self.assertEqual(env["ESN_GUI_SCRIPT"], str((REPO_ROOT / action["script"]).resolve()))
                parsed = json.loads(env["ESN_GUI_PARAMS_JSON"])
                self.assertEqual(parsed["OutputPath"], str(Path(out) / "Reports"))

    def test_process_block_scripts_marked_pipeline_and_use_launcher(self) -> None:
        import json

        launcher_bytes = (REPO_ROOT / "gui" / "ps_launcher.ps1").read_bytes()
        self.assertTrue(launcher_bytes.startswith(b"\xef\xbb\xbf"))
        self.assertFalse(launcher_bytes.startswith(b"\xef\xbb\xbf\xef\xbb\xbf"))

        pipeline_scripts = set()
        for action in ACTIONS:
            text = (REPO_ROOT / action["script"]).read_text(encoding="utf-8-sig", errors="ignore")
            if re.search(r"^\s*process\s*\{", text, re.M):
                pipeline_scripts.add(action["script"])
                self.assertTrue(
                    action.get("pipeline_script"),
                    msg=f"{action['script']} contient process {{}} sans pipeline_script=True",
                )
        self.assertEqual(len(pipeline_scripts), 5)
        for aid in ("ad_threat_hunter", "veeam_immutable_audit"):
            action = get_action(aid)
            assert action is not None
            cmd = build_command(action, REPO_ROOT, params={"Simulate": True}, ps_shell="powershell")
            self.assertIn("-File", cmd)
            self.assertIn("-InputFormat", cmd)
            self.assertEqual(cmd[cmd.index("-InputFormat") + 1], "None")
            self.assertNotIn("-Command", cmd)
            self.assertNotIn("-EncodedCommand", cmd)
            self.assertTrue(cmd[-1].endswith("ps_launcher.ps1"))
            env = build_launcher_env(action, REPO_ROOT, params={"Simulate": True})
            self.assertTrue(json.loads(env["ESN_GUI_PARAMS_JSON"])["Simulate"])

    def test_rejects_values_starting_with_dash(self) -> None:
        action = get_action("incident_analysis")
        assert action is not None
        with self.assertRaises(ValueError):
            build_command(action, REPO_ROOT, params={"ComputerName": "-AutoFix"})

    def test_safe_output_root_falls_back_on_oserror(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            blocker = Path(tmp) / "fichier"
            blocker.write_text("x", encoding="utf-8")
            root, warning = safe_output_root(blocker / "ESN-Toolkit")
            self.assertNotEqual(root, blocker / "ESN-Toolkit")
            self.assertTrue((root / "Reports").is_dir())
            self.assertIsNotNone(warning)
            ok_root, ok_warning = safe_output_root(Path(tmp) / "ok")
            self.assertEqual(ok_root, Path(tmp) / "ok")
            self.assertIsNone(ok_warning)

    def test_runner_status_based_on_return_code(self) -> None:
        import queue

        action = {"label": "Test", "script": "x.ps1"}
        for code, level in ((0, "success"), (3, "warning")):
            q: queue.Queue = queue.Queue()
            runner = ScriptRunner(q)
            with tempfile.TemporaryDirectory() as out:
                runner._execute(
                    [sys.executable, "-c", f"import sys; print('ligne sans emoji'); sys.exit({code})"],
                    action,
                    REPO_ROOT,
                    Path(out),
                    False,
                )
            events = []
            while not q.empty():
                events.append(q.get())
            done = [e for e in events if e["type"] == "done"][0]
            self.assertEqual(done["returncode"], code)
            final_log = [e for e in events if e["type"] == "log"][-1]
            self.assertEqual(final_log["level"], level)

    def test_workflow_release_permissions_scoped_and_requirements_pinned(self) -> None:
        wf = (REPO_ROOT / ".github" / "workflows" / "build-gui.yml").read_text(encoding="utf-8")
        self.assertIn("permissions:\n  contents: read", wf)
        release_block = wf.split("  release:", 1)[1]
        self.assertIn("contents: write", release_block)
        self.assertEqual(wf.count("contents: write"), 1)
        reqs = (REPO_ROOT / "gui" / "requirements.txt").read_text(encoding="utf-8").split()
        self.assertTrue(reqs and all("==" in r for r in reqs), msg=reqs)

    def test_decode_ps_line_utf8_and_cp850_and_cp1252(self) -> None:
        sample = "Système vérifié : succès créé"
        self.assertEqual(decode_ps_line((sample + "\r\n").encode("utf-8")), sample)
        self.assertEqual(decode_ps_line((sample + "\n").encode("cp850"), fallback="cp850"), sample)
        cp1252_only = "Coût € — rapport"
        self.assertEqual(
            decode_ps_line(cp1252_only.encode("cp1252"), fallback="cp1252"),
            cp1252_only,
        )

    def test_list_reports_finds_and_sorts_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rep = root / "Reports"
            rep.mkdir()
            older = rep / "old.html"
            newer = rep / "new.csv"
            ignored = rep / "ignore.exe"
            older.write_text("<h1>old</h1>", encoding="utf-8")
            newer.write_text("a,b\n1,2\n", encoding="utf-8")
            ignored.write_bytes(b"MZ")
            import os

            os.utime(older, (1000, 1000))
            os.utime(newer, (2000, 2000))
            found = list_reports(root)
            self.assertEqual([item["name"] for item in found], ["new.csv", "old.html"])

    def test_spec_supports_onefile_and_onedir(self) -> None:
        spec_path = REPO_ROOT / "gui" / "esn_toolkit.spec"
        src = spec_path.read_text(encoding="utf-8")
        ast.parse(src, filename=str(spec_path))
        self.assertIn("ESN_BUILD_MODE", src)
        self.assertIn("COLLECT(", src)
        self.assertIn("ps_launcher.ps1", src)
        self.assertIn('"upx": False', src)
        self.assertNotIn("uac_admin", src)
        self.assertNotIn('"PIL"', src)

    def test_app_py_syntax_valid(self) -> None:
        for rel in ("gui/app.py", "gui/generate_icon.py", "gui/catalog.py", "gui/runner.py"):
            py_compile.compile(str(REPO_ROOT / rel), doraise=True)

    def test_category_icons_have_no_variation_selector(self) -> None:
        from gui.catalog import CATEGORIES

        for cat in CATEGORIES:
            self.assertNotIn("\ufe0f", cat["icon"], f"U+FE0F dans l'icône de {cat['id']}")
        self.assertNotIn("\ufe0f", (REPO_ROOT / "gui" / "app.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
