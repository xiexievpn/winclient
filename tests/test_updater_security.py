import hashlib
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

WINCLIENT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if WINCLIENT_DIR not in sys.path:
    sys.path.insert(0, WINCLIENT_DIR)

import main as winclient_main  # noqa: E402


class TestUpdaterAllowlist(unittest.TestCase):
    def test_accepts_trusted_https_urls(self):
        valid_urls = [
            "https://xiexievpn.com/cn/win/version.json",
            "https://xiexievpn.com/cn/win/XiexieVPN-Setup-3.1.9-win64.exe",
            "https://www.xiexievpn.com/en/win/XiexieVPN-3.1.9-win64-portable.zip",
            "https://XIEXIEVPN.COM/cn/win/xiexievpn.exe",
            "https://xiexievpn.com:443/cn/win/xiexievpn.exe",
            "https://github.com/xiexievpn/winclient/releases/download/v3.1.9/XiexieVPN-Setup-3.1.9-win64.exe",
            "https://github.com/XieXieVPN/winclient/releases/download/v3.1.9/file.zip",
            "https://objects.githubusercontent.com/github-production-release-asset-2e65be/12345/abc?X-Amz-Signature=deadbeef",
            "https://release-assets.githubusercontent.com/github-production-release-asset/12345/file.exe",
        ]
        for url in valid_urls:
            with self.subTest(url=url):
                self.assertTrue(winclient_main.is_allowed_update_url(url))

    def test_rejects_untrusted_http_spoofed_and_malformed_urls(self):
        invalid_urls = [
            "",
            None,
            "http://xiexievpn.com/cn/win/xiexievpn.exe",
            "http://github.com/xiexievpn/winclient/releases/download/v3.1.9/app.exe",
            "file:///C:/Windows/System32/calc.exe",
            "ftp://xiexievpn.com/win/app.exe",
            "https://xiexievpn.com.evil.com/cn/win/xiexievpn.exe",
            "https://evilxiexievpn.com/cn/win/xiexievpn.exe",
            "https://evil.com/https://xiexievpn.com/app.exe",
            "https://sub.xiexievpn.com/cn/win/xiexievpn.exe",
            "https://xiexievpn.com@evil.com/app.exe",
            "https://user:pass@xiexievpn.com/app.exe",
            "https://xiexievpn.com\\@evil.com/app.exe",
            "https://xiexievpn.com:8443/cn/win/xiexievpn.exe",
            "https://xiexievpn.com./cn/win/xiexievpn.exe",
            "https://xiexievpn.com/",
            "https://xiexievpn.com",
            "https://github.com/otherorg/winclient/releases/download/v1.0/app.exe",
            "https://github.com/xiexievpn",
            "https://github.com/xiexievpn/",
            "https://github.com/xiexievpn/../evil/repo/releases/download/v1/app.exe",
            "https://github.com/xiexievpn/%2e%2e/evil/repo/releases/download/v1/app.exe",
            "https://raw.githubusercontent.com/xiexievpn/winclient/main/app.exe",
            "https://objects.githubusercontent.com.evil.com/asset.exe",
            " https://xiexievpn.com/cn/win/app.exe",
            "https://xiexievpn.com/cn/win/app.exe\r\nEvil: header",
        ]
        for url in invalid_urls:
            with self.subTest(url=url):
                self.assertFalse(winclient_main.is_allowed_update_url(url))

    def test_redirect_validation(self):
        gh_url = "https://github.com/xiexievpn/winclient/releases/download/v3.1.9/app.exe"
        self.assertEqual(
            winclient_main.resolve_allowed_redirect(
                gh_url,
                "https://objects.githubusercontent.com/github-production-release-asset/123/app.exe",
            ),
            "https://objects.githubusercontent.com/github-production-release-asset/123/app.exe",
        )
        self.assertEqual(
            winclient_main.resolve_allowed_redirect(
                "https://xiexievpn.com/cn/win/latest",
                "/cn/win/XiexieVPN-Setup-3.1.9-win64.exe",
            ),
            "https://xiexievpn.com/cn/win/XiexieVPN-Setup-3.1.9-win64.exe",
        )
        self.assertIsNone(
            winclient_main.resolve_allowed_redirect(gh_url, "http://objects.githubusercontent.com/asset.exe")
        )
        self.assertIsNone(
            winclient_main.resolve_allowed_redirect(gh_url, "https://xiexievpn.com.evil.com/asset.exe")
        )
        self.assertIsNone(
            winclient_main.resolve_allowed_redirect(gh_url, "https://github.com/attacker/repo/app.exe")
        )


class TestUpdaterSha256Verification(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sample_path = os.path.join(self.tmp.name, "sample.bin")
        self.sample_bytes = b"MZ" + b"XiexieVPN-verified-payload" * 4096
        with open(self.sample_path, "wb") as f:
            f.write(self.sample_bytes)
        self.expected_sha = hashlib.sha256(self.sample_bytes).hexdigest()

    def tearDown(self):
        self.tmp.cleanup()

    def test_sha256_accepts_matching_lowercase_and_uppercase(self):
        ok, reason, actual = winclient_main.verify_file_sha256(self.sample_path, self.expected_sha)
        self.assertTrue(ok)
        self.assertEqual(reason, "ok")
        self.assertEqual(actual, self.expected_sha)

        ok_upper, reason_upper, _ = winclient_main.verify_file_sha256(self.sample_path, self.expected_sha.upper())
        self.assertTrue(ok_upper)
        self.assertEqual(reason_upper, "ok")

    def test_sha256_fails_closed_on_mismatch(self):
        wrong_sha = "0" * 64
        ok, reason, actual = winclient_main.verify_file_sha256(self.sample_path, wrong_sha)
        self.assertFalse(ok)
        self.assertEqual(reason, "sha256_mismatch")
        self.assertEqual(actual, self.expected_sha)

    def test_sha256_fails_closed_on_missing_or_malformed_hash(self):
        for bad_hash in (None, "", "   ", "deadbeef", "g" * 64, self.expected_sha + "0"):
            with self.subTest(bad_hash=bad_hash):
                ok, reason, _ = winclient_main.verify_file_sha256(self.sample_path, bad_hash)
                self.assertFalse(ok)
                self.assertEqual(reason, "missing_or_invalid_sha256")

    def test_sha256_fails_closed_on_missing_file(self):
        ok, reason, _ = winclient_main.verify_file_sha256(
            os.path.join(self.tmp.name, "nonexistent.exe"),
            self.expected_sha,
        )
        self.assertFalse(ok)
        self.assertEqual(reason, "file_missing")

    def test_download_file_rejects_disallowed_url_without_network(self):
        out_path = os.path.join(self.tmp.name, "blocked.exe")
        with mock.patch.object(winclient_main.requests, "Session") as mock_sess:
            ok = winclient_main.download_file(
                "https://xiexievpn.com.evil.com/app.exe",
                out_path,
                expected_sha256=self.expected_sha,
            )
            self.assertFalse(ok)
            mock_sess.assert_not_called()

    def test_show_update_dialog_fails_closed_without_sha256_or_untrusted_url(self):
        with mock.patch.dict(os.environ, {"WINDOWS_STORE_BUILD": "0"}), \
             mock.patch.object(winclient_main, "messagebox") as mock_mb, \
             mock.patch.object(winclient_main, "download_and_replace") as mock_dl, \
             mock.patch.object(winclient_main, "_exit_for_mandatory_update") as mock_exit:
            winclient_main.show_update_dialog({
                "version": "9.9.9",
                "downloadUrl": "https://xiexievpn.com/cn/win/xiexievpn.exe",
                "updateType": "force",
            })
            mock_dl.assert_not_called()
            mock_mb.showerror.assert_called_once()
            mock_exit.assert_called_once()

            mock_mb.reset_mock()
            mock_exit.reset_mock()
            winclient_main.show_update_dialog({
                "version": "9.9.9",
                "downloadUrl": "https://xiexievpn.com.evil.com/xiexievpn.exe",
                "sha256": self.expected_sha,
                "updateType": "force",
            })
            mock_dl.assert_not_called()
            mock_mb.showerror.assert_called_once()
            mock_exit.assert_called_once()

    def test_force_update_gate_exits_on_decline_and_downloads_on_accept(self):
        manifest = {
            "version": "9.9.9",
            "downloadUrl": "https://xiexievpn.com/cn/win/xiexievpn.exe",
            "sha256": self.expected_sha,
            "updateType": "force",
            "releaseNotes": "Mandatory security update",
        }
        with mock.patch.dict(os.environ, {"WINDOWS_STORE_BUILD": "0"}), \
             mock.patch.object(winclient_main, "messagebox") as mock_mb, \
             mock.patch.object(winclient_main, "download_and_replace") as mock_dl, \
             mock.patch.object(winclient_main, "_exit_for_mandatory_update") as mock_exit:
            # Declining a force update exits the outdated client cleanly (no bypass).
            mock_mb.askyesno.return_value = False
            winclient_main.show_update_dialog(manifest)
            mock_mb.askyesno.assert_called_once()
            mock_dl.assert_not_called()
            mock_exit.assert_called_once()

            # Accepting a force update proceeds to verified download_and_replace(is_force=True).
            mock_mb.reset_mock()
            mock_exit.reset_mock()
            mock_mb.askyesno.return_value = True
            winclient_main.show_update_dialog(manifest)
            mock_dl.assert_called_once_with(manifest["downloadUrl"], self.expected_sha, is_force=True)
            mock_exit.assert_not_called()

            # Declining an optional update does NOT exit.
            mock_mb.reset_mock()
            mock_dl.reset_mock()
            mock_exit.reset_mock()
            mock_mb.askyesno.return_value = False
            optional_manifest = dict(manifest, updateType="optional")
            winclient_main.show_update_dialog(optional_manifest)
            mock_dl.assert_not_called()
            mock_exit.assert_not_called()

    def test_msix_skips_force_update_dialog_completely(self):
        with mock.patch.dict(os.environ, {"WINDOWS_STORE_BUILD": "1"}), \
             mock.patch.object(winclient_main, "messagebox") as mock_mb, \
             mock.patch.object(winclient_main, "download_and_replace") as mock_dl, \
             mock.patch.object(winclient_main, "_exit_for_mandatory_update") as mock_exit:
            winclient_main.show_update_dialog({
                "version": "9.9.9",
                "downloadUrl": "https://xiexievpn.com/cn/win/xiexievpn.exe",
                "sha256": self.expected_sha,
                "updateType": "force",
            })
            mock_mb.askyesno.assert_not_called()
            mock_mb.showerror.assert_not_called()
            mock_dl.assert_not_called()
            mock_exit.assert_not_called()

    def test_tongbu_version_and_packaging_contract(self):
        import re
        with open(os.path.join(WINCLIENT_DIR, "main.py"), "r", encoding="utf-8") as f:
            main_src = f.read()
        # Exact regex used by tongbu-cli/winBuild.js (bumpWinVersion / readWinVersion)
        m = re.search(r'(CURRENT_VERSION\s*=\s*["\'])([^"\']+)(["\'])', main_src)
        self.assertIsNotNone(m)
        parts = m.group(2).split(".")
        self.assertGreaterEqual(len(parts), 3)
        self.assertTrue(all(p.isdigit() for p in parts))

        # Direct-download spec must be --onefile (no COLLECT) with upx=False.
        with open(os.path.join(WINCLIENT_DIR, "xiexievpn.spec"), "r", encoding="utf-8") as f:
            onefile_spec = f.read()
        self.assertIn("upx=False", onefile_spec)
        self.assertNotIn("upx=True", onefile_spec)
        self.assertNotIn("COLLECT(", onefile_spec)
        self.assertNotIn("exclude_binaries=True", onefile_spec)

        # Microsoft Store MSIX spec must be --onedir (COLLECT) with upx=False and no wintun.dll.
        with open(os.path.join(WINCLIENT_DIR, "xiexievpn_msix.spec"), "r", encoding="utf-8") as f:
            msix_spec = f.read()
        self.assertIn("upx=False", msix_spec)
        self.assertNotIn("upx=True", msix_spec)
        self.assertIn("exclude_binaries=True", msix_spec)
        self.assertIn("COLLECT(", msix_spec)
        self.assertNotIn("wintun.dll", msix_spec)

        with open(os.path.join(WINCLIENT_DIR, ".github", "workflows", "build-windows.yml"), "r", encoding="utf-8") as f:
            wf_src = f.read()
        self.assertIn("name: xiexievpn-windows", wf_src)
        self.assertIn("release-artifacts/xiexievpn.exe", wf_src)
        self.assertIn("xiexievpn.spec", wf_src)
        self.assertIn("xiexievpn_msix.spec", wf_src)
        self.assertIn("actions/attest@v4", wf_src)
        self.assertNotIn("installer.iss", wf_src)
        self.assertNotIn("ISCC.exe", wf_src)

    def test_atomic_exe_self_replacement_renames_to_old_and_relaunches_detached(self):
        with tempfile.TemporaryDirectory() as app_dir, tempfile.TemporaryDirectory() as dl_dir:
            current_exe = os.path.join(app_dir, "xiexievpn.exe")
            stale_old = current_exe + ".old"
            verified_new = os.path.join(dl_dir, "xiexievpn_update_abcd1234.exe")

            with open(current_exe, "wb") as f:
                f.write(b"MZ-OLD-VERSION")
            with open(stale_old, "wb") as f:
                f.write(b"MZ-STALE-OLD")
            with open(verified_new, "wb") as f:
                f.write(b"MZ-NEW-VERSION")

            with mock.patch.object(winclient_main.sys, "platform", "win32"), \
                 mock.patch.object(winclient_main.subprocess, "Popen") as mock_popen:
                mode, launched = winclient_main.apply_verified_exe_update(
                    verified_new,
                    current_exe=current_exe,
                    is_frozen=True,
                )

            self.assertEqual(mode, "replaced")
            self.assertEqual(launched, os.path.abspath(current_exe))
            with open(current_exe, "rb") as f:
                self.assertEqual(f.read(), b"MZ-NEW-VERSION")
            with open(stale_old, "rb") as f:
                self.assertEqual(f.read(), b"MZ-OLD-VERSION")
            self.assertFalse(os.path.exists(current_exe + ".new"))

            expected_flags = (
                getattr(winclient_main.subprocess, "DETACHED_PROCESS", 0x00000008)
                | getattr(winclient_main.subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
            )
            mock_popen.assert_called_once_with(
                [os.path.abspath(current_exe)],
                cwd=os.path.abspath(app_dir),
                creationflags=expected_flags,
                close_fds=True,
            )

    def test_atomic_exe_update_readonly_permission_error_falls_back_cleanly(self):
        with tempfile.TemporaryDirectory() as app_dir, tempfile.TemporaryDirectory() as dl_dir:
            current_exe = os.path.join(app_dir, "xiexievpn.exe")
            verified_new = os.path.join(dl_dir, "xiexievpn_update_12345678.exe")
            with open(current_exe, "wb") as f:
                f.write(b"MZ-READONLY-ORIG")
            with open(verified_new, "wb") as f:
                f.write(b"MZ-NEW-DOWNLOADED")

            with mock.patch.object(winclient_main.os, "replace", side_effect=PermissionError("read-only dir")), \
                 mock.patch.object(winclient_main.shutil, "copy2", side_effect=PermissionError("read-only dir")), \
                 mock.patch.object(winclient_main.subprocess, "Popen") as mock_popen:
                mode, launched = winclient_main.apply_verified_exe_update(
                    verified_new,
                    current_exe=current_exe,
                    is_frozen=True,
                )

            self.assertEqual(mode, "fallback_launched")
            self.assertEqual(launched, os.path.abspath(verified_new))
            with open(current_exe, "rb") as f:
                self.assertEqual(f.read(), b"MZ-READONLY-ORIG")
            mock_popen.assert_called_once()
            self.assertEqual(mock_popen.call_args[0][0], [os.path.abspath(verified_new)])

    def test_atomic_exe_update_rolls_back_if_second_replace_fails(self):
        with tempfile.TemporaryDirectory() as app_dir:
            current_exe = os.path.join(app_dir, "xiexievpn.exe")
            staged_new = current_exe + ".new"
            with open(current_exe, "wb") as f:
                f.write(b"MZ-ORIG")
            with open(staged_new, "wb") as f:
                f.write(b"MZ-NEW")

            real_replace = os.replace
            calls = {"count": 0}

            def flaky_replace(src, dst):
                calls["count"] += 1
                # Let current_exe -> .old succeed, fail staged_new -> current_exe, allow rollback!
                if calls["count"] == 2:
                    raise PermissionError("AV lock")
                return real_replace(src, dst)

            with mock.patch.object(winclient_main.os, "replace", side_effect=flaky_replace), \
                 mock.patch.object(winclient_main.subprocess, "Popen") as mock_popen:
                mode, launched = winclient_main.apply_verified_exe_update(
                    staged_new,
                    current_exe=current_exe,
                    is_frozen=True,
                )

            self.assertEqual(mode, "fallback_launched")
            # Original xiexievpn.exe must be rolled back intact!
            with open(current_exe, "rb") as f:
                self.assertEqual(f.read(), b"MZ-ORIG")
            self.assertTrue(launched.endswith(".exe"))
            mock_popen.assert_called_once()
            if os.path.exists(launched) and launched != current_exe:
                os.remove(launched)

    def test_atomic_exe_update_unfrozen_dev_mode_does_not_overwrite_python(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fake_python = os.path.join(tmpdir, "python.exe")
            verified_new = os.path.join(tmpdir, "xiexievpn_update_dev.exe")
            with open(fake_python, "wb") as f:
                f.write(b"MZ-PYTHON")
            with open(verified_new, "wb") as f:
                f.write(b"MZ-NEW")

            with mock.patch.object(winclient_main.subprocess, "Popen") as mock_popen:
                mode, launched = winclient_main.apply_verified_exe_update(
                    verified_new,
                    current_exe=fake_python,
                    is_frozen=False,
                )

            self.assertEqual(mode, "fallback_launched")
            self.assertEqual(launched, os.path.abspath(verified_new))
            with open(fake_python, "rb") as f:
                self.assertEqual(f.read(), b"MZ-PYTHON")
            self.assertFalse(os.path.exists(fake_python + ".old"))
            mock_popen.assert_called_once()

    def test_cleanup_stale_old_exe_removes_old_and_handles_msix_and_errors(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            current_exe = os.path.join(tmpdir, "xiexievpn.exe")
            old_exe = current_exe + ".old"
            with open(current_exe, "wb") as f:
                f.write(b"MZ-NEW")
            with open(old_exe, "wb") as f:
                f.write(b"MZ-OLD")

            # Skipped in MSIX Store mode.
            with mock.patch.dict(os.environ, {"WINDOWS_STORE_BUILD": "1"}):
                self.assertFalse(winclient_main.cleanup_stale_old_exe(current_exe=current_exe))
                self.assertTrue(os.path.exists(old_exe))

            # Ignores OSError cleanly if old file is still locked.
            with mock.patch.dict(os.environ, {"WINDOWS_STORE_BUILD": "0"}), \
                 mock.patch.object(winclient_main.os, "remove", side_effect=PermissionError("locked")):
                self.assertFalse(
                    winclient_main.cleanup_stale_old_exe(current_exe=current_exe, retries=2, retry_delay=0)
                )
                self.assertTrue(os.path.exists(old_exe))

            # Removes leftover .old cleanly on normal startup.
            with mock.patch.dict(os.environ, {"WINDOWS_STORE_BUILD": "0"}):
                self.assertTrue(
                    winclient_main.cleanup_stale_old_exe(current_exe=current_exe, retries=1, retry_delay=0)
                )
                self.assertFalse(os.path.exists(old_exe))
                self.assertFalse(
                    winclient_main.cleanup_stale_old_exe(current_exe=current_exe, retries=1, retry_delay=0)
                )


class TestMsixAndSingboxModes(unittest.TestCase):
    def test_msix_env_flag_disables_self_updater(self):
        with mock.patch.dict(os.environ, {"WINDOWS_STORE_BUILD": "1"}):
            self.assertTrue(winclient_main.is_msix_package())
            with mock.patch.object(winclient_main.requests, "Session") as mock_sess:
                self.assertIsNone(winclient_main.check_for_updates())
                mock_sess.assert_not_called()

    def test_msix_marker_file_detection(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            marker = os.path.join(tmpdir, winclient_main.MSIX_MARKER_FILENAME)
            with open(marker, "w", encoding="utf-8") as f:
                f.write("store-msix")
            with mock.patch.dict(os.environ, {"WINDOWS_STORE_BUILD": ""}), \
                 mock.patch.object(winclient_main, "get_exe_dir", return_value=tmpdir):
                self.assertTrue(winclient_main.is_msix_package())

    def test_generate_singbox_config_system_proxy_vs_tun(self):
        outbound = {"type": "direct", "tag": "proxy"}
        with tempfile.TemporaryDirectory() as tmpdir:
            proxy_cfg_path = os.path.join(tmpdir, "proxy.json")
            with mock.patch.dict(os.environ, {"WINDOWS_STORE_BUILD": "0"}):
                self.assertTrue(
                    winclient_main.generate_singbox_config(outbound, use_tun=False, config_path=proxy_cfg_path)
                )
            with open(proxy_cfg_path, "r", encoding="utf-8") as f:
                proxy_cfg = json.load(f)
            inbound_types = [ib["type"] for ib in proxy_cfg["inbounds"]]
            self.assertNotIn("tun", inbound_types)
            self.assertEqual(inbound_types, ["mixed", "mixed"])

            tun_cfg_path = os.path.join(tmpdir, "tun.json")
            with mock.patch.dict(os.environ, {"WINDOWS_STORE_BUILD": "0"}):
                self.assertTrue(
                    winclient_main.generate_singbox_config(outbound, use_tun=True, config_path=tun_cfg_path)
                )
            with open(tun_cfg_path, "r", encoding="utf-8") as f:
                tun_cfg = json.load(f)
            self.assertEqual([ib["type"] for ib in tun_cfg["inbounds"]], ["tun", "mixed", "mixed"])

            # MSIX Store mode must force TUN off even if use_tun=True is passed.
            store_cfg_path = os.path.join(tmpdir, "store.json")
            with mock.patch.dict(os.environ, {"WINDOWS_STORE_BUILD": "1"}):
                self.assertTrue(
                    winclient_main.generate_singbox_config(outbound, use_tun=True, config_path=store_cfg_path)
                )
            with open(store_cfg_path, "r", encoding="utf-8") as f:
                store_cfg = json.load(f)
            self.assertNotIn("tun", [ib["type"] for ib in store_cfg["inbounds"]])

    def test_request_tun_elevation_releases_and_reacquires_mutex(self):
        events = []
        fake_win32api = mock.MagicMock()
        fake_win32api.CloseHandle.side_effect = lambda h: events.append(("close", h))
        fake_win32event = mock.MagicMock()
        fake_win32event.CreateMutex.side_effect = lambda sa, init, name: (
            events.append(("create", name)) or "REACQUIRED_HANDLE"
        )
        fake_windll = mock.MagicMock()
        fake_cleanup = mock.MagicMock(side_effect=lambda final=False: events.append(("cleanup", final)))

        def shell_ok(*args):
            events.append(("shell_exec", winclient_main.mutex))
            return 42

        fake_windll.shell32.ShellExecuteW.side_effect = shell_ok

        # 1. Success path: mutex released strictly BEFORE ShellExecuteW, cleanup runs ONLY AFTER rc > 32.
        with mock.patch.dict(os.environ, {"WINDOWS_STORE_BUILD": "0"}), \
             mock.patch.object(winclient_main.sys, "platform", "win32"), \
             mock.patch.object(winclient_main, "win32api", fake_win32api), \
             mock.patch.object(winclient_main, "win32event", fake_win32event), \
             mock.patch.object(winclient_main, "cleanup_proxy_silent", fake_cleanup), \
             mock.patch.object(winclient_main.ctypes, "windll", fake_windll, create=True):
            winclient_main.mutex = "ORIG_HANDLE"
            self.assertTrue(winclient_main.request_tun_elevation())
            self.assertIsNone(winclient_main.mutex)
            self.assertEqual(
                events,
                [("close", "ORIG_HANDLE"), ("shell_exec", None), ("cleanup", False)],
            )

        # 2. UAC cancelled (rc <= 32): mutex released before ShellExecuteW, then re-acquired; NO cleanup!
        events.clear()
        fake_cleanup.reset_mock()
        fake_windll.shell32.ShellExecuteW.side_effect = lambda *args: (
            events.append(("shell_exec", winclient_main.mutex)) or 5
        )
        with mock.patch.dict(os.environ, {"WINDOWS_STORE_BUILD": "0"}), \
             mock.patch.object(winclient_main.sys, "platform", "win32"), \
             mock.patch.object(winclient_main, "win32api", fake_win32api), \
             mock.patch.object(winclient_main, "win32event", fake_win32event), \
             mock.patch.object(winclient_main, "cleanup_proxy_silent", fake_cleanup), \
             mock.patch.object(winclient_main.ctypes, "windll", fake_windll, create=True):
            winclient_main.mutex = "ORIG_HANDLE_2"
            self.assertFalse(winclient_main.request_tun_elevation())
            self.assertEqual(winclient_main.mutex, "REACQUIRED_HANDLE")
            fake_cleanup.assert_not_called()
            self.assertEqual(
                events,
                [
                    ("close", "ORIG_HANDLE_2"),
                    ("shell_exec", None),
                    ("create", winclient_main.SINGLE_INSTANCE_MUTEX_NAME),
                ],
            )

        # 3. ShellExecuteW exception: mutex re-acquired, returns False, NO cleanup!
        events.clear()
        fake_cleanup.reset_mock()
        def shell_boom(*args):
            events.append(("shell_exec", winclient_main.mutex))
            raise OSError("UAC error")

        fake_windll.shell32.ShellExecuteW.side_effect = shell_boom
        with mock.patch.dict(os.environ, {"WINDOWS_STORE_BUILD": "0"}), \
             mock.patch.object(winclient_main.sys, "platform", "win32"), \
             mock.patch.object(winclient_main, "win32api", fake_win32api), \
             mock.patch.object(winclient_main, "win32event", fake_win32event), \
             mock.patch.object(winclient_main, "cleanup_proxy_silent", fake_cleanup), \
             mock.patch.object(winclient_main.ctypes, "windll", fake_windll, create=True):
            winclient_main.mutex = "ORIG_HANDLE_3"
            self.assertFalse(winclient_main.request_tun_elevation())
            self.assertEqual(winclient_main.mutex, "REACQUIRED_HANDLE")
            fake_cleanup.assert_not_called()
            self.assertEqual(
                events,
                [
                    ("close", "ORIG_HANDLE_3"),
                    ("shell_exec", None),
                    ("create", winclient_main.SINGLE_INSTANCE_MUTEX_NAME),
                ],
            )
            winclient_main.mutex = None


class _FakeBoolVar:
    def __init__(self, value=False):
        self._value = bool(value)

    def get(self):
        return self._value

    def set(self, value):
        self._value = bool(value)


class _FakeWidget:
    def __init__(self, state="normal"):
        self.props = {"state": state}

    def config(self, **kwargs):
        self.props.update(kwargs)


class _SyncWindow:
    def __init__(self):
        self.scheduled = []

    def after(self, delay, func, *args):
        self.scheduled.append((delay, func, args))
        func(*args)


class _ImmediateThread:
    def __init__(self, target=None, args=(), kwargs=None, daemon=None):
        self._target = target
        self._args = args
        self._kwargs = kwargs or {}
        self.daemon = daemon

    def start(self):
        if self._target:
            self._target(*self._args, **self._kwargs)


class TestStabilityAndModeFixes(unittest.TestCase):
    def setUp(self):
        winclient_main.load_language()

    def test_n1_ensure_config_matches_mode_adds_and_strips_tun_atomically(self):
        outbound = {"type": "direct", "tag": "proxy"}
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_path = os.path.join(tmpdir, "config.json")
            expected_tun_path = os.path.join(tmpdir, "expected_tun.json")
            with mock.patch.dict(os.environ, {"WINDOWS_STORE_BUILD": "0"}):
                winclient_main.generate_singbox_config(outbound, use_tun=False, config_path=cfg_path)
                winclient_main.generate_singbox_config(outbound, use_tun=True, config_path=expected_tun_path)
                with open(expected_tun_path, "r", encoding="utf-8") as f:
                    expected_tun_inbound = json.load(f)["inbounds"][0]

                # UAC relaunch into TUN mode before fetch_subscription completes: must prepend tun-in.
                self.assertTrue(winclient_main._ensure_config_matches_mode(cfg_path, use_tun=True))
                with open(cfg_path, "r", encoding="utf-8") as f:
                    upgraded = json.load(f)
                self.assertEqual([ib["type"] for ib in upgraded["inbounds"]], ["tun", "mixed", "mixed"])
                self.assertEqual(upgraded["inbounds"][0], expected_tun_inbound)

                # Idempotent when already matching.
                self.assertFalse(winclient_main._ensure_config_matches_mode(cfg_path, use_tun=True))

                # Switching back to System Proxy strips tun-in.
                self.assertTrue(winclient_main._ensure_config_matches_mode(cfg_path, use_tun=False))
                with open(cfg_path, "r", encoding="utf-8") as f:
                    downgraded = json.load(f)
                self.assertEqual([ib["type"] for ib in downgraded["inbounds"]], ["mixed", "mixed"])

            # MSIX Store mode must never add tun-in even if use_tun=True is passed.
            with mock.patch.dict(os.environ, {"WINDOWS_STORE_BUILD": "1"}):
                self.assertFalse(winclient_main._ensure_config_matches_mode(cfg_path, use_tun=True))
                with open(cfg_path, "r", encoding="utf-8") as f:
                    store_cfg = json.load(f)
                self.assertNotIn("tun", [ib["type"] for ib in store_cfg["inbounds"]])

    def test_automatic_mode_selection_direct_tun_vs_msix_system_proxy(self):
        # 1. Direct build defaults to Global TUN mode when elevated (or on direct startup).
        with mock.patch.dict(os.environ, {"WINDOWS_STORE_BUILD": "0"}), \
             mock.patch.object(winclient_main.sys, "platform", "win32"), \
             mock.patch.object(winclient_main, "is_admin", return_value=True):
            winclient_main.init_runtime_mode()
            self.assertTrue(winclient_main.active_use_tun)

        # 2. Direct build non-admin calls native ShellExecuteW('runas') via ensure_single_instance.
        with mock.patch.dict(os.environ, {"WINDOWS_STORE_BUILD": "0"}), \
             mock.patch.object(winclient_main.sys, "platform", "win32"), \
             mock.patch.object(winclient_main, "is_admin", return_value=False), \
             mock.patch.object(winclient_main, "win32event", None), \
             mock.patch.object(winclient_main, "request_tun_elevation", return_value=True) as mock_elev, \
             mock.patch.object(winclient_main.sys, "exit", side_effect=SystemExit(0)):
            with self.assertRaises(SystemExit):
                winclient_main.ensure_single_instance()
            mock_elev.assert_called_once()

        # 3. Direct build cleanly falls back to System Proxy if user cancels UAC on startup.
        with mock.patch.dict(os.environ, {"WINDOWS_STORE_BUILD": "0"}), \
             mock.patch.object(winclient_main.sys, "platform", "win32"), \
             mock.patch.object(winclient_main, "is_admin", return_value=False), \
             mock.patch.object(winclient_main, "win32event", None), \
             mock.patch.object(winclient_main, "request_tun_elevation", return_value=False) as mock_elev:
            winclient_main.ensure_single_instance()
            mock_elev.assert_called_once()
            self.assertFalse(winclient_main.active_use_tun)

        # 4. Microsoft Store MSIX silently defaults to System Proxy (no runas, updater disabled).
        with mock.patch.dict(os.environ, {"WINDOWS_STORE_BUILD": "1"}), \
             mock.patch.object(winclient_main.sys, "platform", "win32"), \
             mock.patch.object(winclient_main, "is_admin", return_value=False), \
             mock.patch.object(winclient_main, "win32event", None), \
             mock.patch.object(winclient_main, "request_tun_elevation") as mock_elev:
            winclient_main.ensure_single_instance()
            mock_elev.assert_not_called()
            self.assertFalse(winclient_main.active_use_tun)
            self.assertIsNone(winclient_main.check_for_updates())

    def test_minimal_ui_has_no_mode_switcher_clutter_or_av_dropper_patterns(self):
        with open(os.path.join(WINCLIENT_DIR, "main.py"), "r", encoding="utf-8") as f:
            main_src = f.read()
        with open(os.path.join(WINCLIENT_DIR, "languages.json"), "r", encoding="utf-8") as f:
            lang_src = f.read()

        for clutter in (
            "chk_tun_mode",
            "mode_label",
            "update_mode_display",
            "on_tun_mode_toggle",
            "TUN 全局模式",
            "TUN Global Mode",
            "mode_system_proxy",
            "mode_store_edition",
        ):
            self.assertNotIn(clutter, main_src)
            self.assertNotIn(clutter, lang_src)

        for forbidden in ("getadmin.vbs", "e:JScript", "ExecutionPolicy Bypass", "upx=True"):
            self.assertNotIn(forbidden, main_src)

    def test_w6_region_switch_restarts_core_only_once_and_failed_restores_cleanly(self):
        selector = object.__new__(winclient_main.RegionSelector)
        selector.uuid = "a" * 32
        selector.current_zone = "us"
        selector.target_flag_code = "jp"
        selector.switching = False
        selector.max_progress = 0
        selector.flag_buttons = {}
        selector.title_label = _FakeWidget()
        selector.protocol = mock.MagicMock()
        selector._update_progress_display = mock.MagicMock()
        selector.force_ui_refresh = mock.MagicMock()
        selector.highlight_flag = mock.MagicMock()
        selector.close_window = mock.MagicMock()
        selector.after = mock.MagicMock(side_effect=lambda delay, fn, *a: fn(*a) if delay == 1000 else None)

        fake_win = _SyncWindow()
        btn_open = _FakeWidget(state="disabled")
        btn_close = _FakeWidget(state="normal")
        proto_lbl = _FakeWidget()
        sample_vless = (
            "vless://11111111-1111-1111-1111-111111111111@example.com:443"
            "?security=reality&pbk=testkey&sid=1234&sni=example.com#jp"
        )

        with mock.patch.object(winclient_main, "window", fake_win), \
             mock.patch.object(winclient_main, "proxy_state", 1), \
             mock.patch.object(winclient_main, "is_manual_switching", False), \
             mock.patch.object(winclient_main, "config_ready", False), \
             mock.patch.object(winclient_main, "current_node_url", None), \
             mock.patch.object(winclient_main, "pending_autostart", False), \
             mock.patch.object(winclient_main, "btn_general_proxy", btn_open, create=True), \
             mock.patch.object(winclient_main, "btn_close_proxy", btn_close, create=True), \
             mock.patch.object(winclient_main, "protocol_label", proto_lbl), \
             mock.patch.object(winclient_main, "update_region_display"), \
             mock.patch.object(winclient_main, "stop_singbox_core") as mock_stop, \
             mock.patch.object(winclient_main, "start_singbox_core") as mock_start, \
             mock.patch.object(winclient_main, "speed_test_nodes", return_value={"protocol": "vless", "url": sample_vless, "ping": 50}), \
             mock.patch.object(winclient_main, "write_vless_config", return_value=True), \
             mock.patch.object(winclient_main.threading, "Thread", _ImmediateThread):
            selector.switch_region("jp")
            mock_stop.assert_called_once()
            self.assertEqual(winclient_main.proxy_state, 0)
            self.assertEqual(btn_close.props["state"], "disabled")
            self.assertEqual(btn_open.props["state"], "normal")

            # Complete config update -> update_ui() -> _on_config_ready -> _on_switch_success.
            selector._handle_poll_success(sample_vless)
            self.assertEqual(mock_start.call_count, 1)
            self.assertEqual(winclient_main.proxy_state, 1)
            self.assertEqual(btn_open.props["state"], "disabled")
            self.assertEqual(btn_close.props["state"], "normal")

        # Verify _on_switch_failed restores cleanly for both limit tip and generic failure.
        with mock.patch.object(winclient_main, "proxy_state", 0), \
             mock.patch.object(winclient_main, "btn_general_proxy", btn_open, create=True), \
             mock.patch.object(winclient_main, "btn_close_proxy", btn_close, create=True), \
             mock.patch.object(winclient_main, "start_singbox_core") as mock_start, \
             mock.patch.object(winclient_main, "fetch_subscription") as mock_fetch, \
             mock.patch.object(winclient_main, "messagebox"):
            selector.was_vpn_on = True
            selector._on_switch_failed("limit", is_limit_tip=True)
            mock_start.assert_called_once()
            self.assertEqual(winclient_main.proxy_state, 1)
            self.assertEqual(btn_open.props["state"], "disabled")
            self.assertEqual(btn_close.props["state"], "normal")

            winclient_main.proxy_state = 0
            selector.was_vpn_on = True
            selector._on_switch_failed("boom", is_limit_tip=False)
            mock_fetch.assert_called_once_with(selector.uuid)
            self.assertEqual(winclient_main.proxy_state, 1)
            self.assertEqual(btn_open.props["state"], "disabled")
            self.assertEqual(btn_close.props["state"], "normal")

    def test_w4_403_expiration_cleans_up_proxy_and_shows_single_alert(self):
        fake_win = _SyncWindow()
        btn_open = _FakeWidget(state="disabled")
        btn_close = _FakeWidget(state="normal")
        proto_lbl = _FakeWidget()

        resp_403 = mock.MagicMock(status_code=403, text="Subscription expired")
        fake_sess = mock.MagicMock()
        fake_sess.__enter__.return_value = fake_sess
        fake_sess.get.return_value = resp_403

        with mock.patch.object(winclient_main, "window", fake_win), \
             mock.patch.object(winclient_main, "proxy_state", 1), \
             mock.patch.object(winclient_main, "_expired_notice_shown", False), \
             mock.patch.object(winclient_main, "btn_general_proxy", btn_open, create=True), \
             mock.patch.object(winclient_main, "btn_close_proxy", btn_close, create=True), \
             mock.patch.object(winclient_main, "protocol_label", proto_lbl), \
             mock.patch.object(winclient_main, "create_direct_session", return_value=fake_sess), \
             mock.patch.object(winclient_main, "post_api_with_failover", return_value=resp_403), \
             mock.patch.object(winclient_main, "stop_singbox_core") as mock_stop, \
             mock.patch.object(winclient_main, "parse_and_write_config_async") as mock_parse, \
             mock.patch.object(winclient_main, "messagebox") as mock_mb, \
             mock.patch.object(winclient_main.threading, "Thread", _ImmediateThread):
            # First 403 triggers cleanup + single alert.
            winclient_main.fetch_subscription("a" * 32, from_watchdog=True)
            mock_stop.assert_called_once_with(kill_stray=True)
            mock_parse.assert_not_called()
            self.assertEqual(winclient_main.proxy_state, 0)
            self.assertEqual(btn_close.props["state"], "disabled")
            self.assertEqual(btn_open.props["state"], "normal")
            self.assertEqual(proto_lbl.props.get("text"), winclient_main.get_message("expired"))
            mock_mb.showwarning.assert_called_once_with(
                winclient_main.get_text("app_title"),
                winclient_main.get_message("expired"),
            )

            # Second 403 must NOT spam another popup.
            winclient_main.fetch_subscription("a" * 32, from_watchdog=True)
            mock_mb.showwarning.assert_called_once()

    def test_w4_network_errors_and_5xx_do_not_trigger_expiration_disconnect(self):
        fake_win = _SyncWindow()
        resp_502 = mock.MagicMock(status_code=502, text="Bad Gateway")
        fake_sess = mock.MagicMock()
        fake_sess.__enter__.return_value = fake_sess
        fake_sess.get.side_effect = RuntimeError("timeout")

        with mock.patch.object(winclient_main, "window", fake_win), \
             mock.patch.object(winclient_main, "proxy_state", 1), \
             mock.patch.object(winclient_main, "_expired_notice_shown", False), \
             mock.patch.object(winclient_main, "create_direct_session", return_value=fake_sess), \
             mock.patch.object(winclient_main, "post_api_with_failover", return_value=resp_502), \
             mock.patch.object(winclient_main, "stop_singbox_core") as mock_stop, \
             mock.patch.object(winclient_main, "messagebox") as mock_mb, \
             mock.patch.object(winclient_main.threading, "Thread", _ImmediateThread):
            winclient_main.fetch_subscription("a" * 32, from_watchdog=True)
            mock_stop.assert_not_called()
            mock_mb.showwarning.assert_not_called()
            self.assertEqual(winclient_main.proxy_state, 1)

    def test_w4_sub_403_with_valid_getuserinfo_200_does_not_false_expire(self):
        fake_win = _SyncWindow()
        resp_403 = mock.MagicMock(status_code=403, text="edge block")
        sample_vless = (
            "vless://11111111-1111-1111-1111-111111111111@example.com:443"
            "?security=reality&pbk=testkey&sid=1234&sni=example.com#jp"
        )
        resp_200 = mock.MagicMock(status_code=200)
        resp_200.json.return_value = {"zone": "jp", "v2rayurl": sample_vless}
        fake_sess = mock.MagicMock()
        fake_sess.__enter__.return_value = fake_sess
        fake_sess.get.return_value = resp_403

        with mock.patch.object(winclient_main, "window", fake_win), \
             mock.patch.object(winclient_main, "proxy_state", 1), \
             mock.patch.object(winclient_main, "_expired_notice_shown", False), \
             mock.patch.object(winclient_main, "create_direct_session", return_value=fake_sess), \
             mock.patch.object(winclient_main, "post_api_with_failover", return_value=resp_200), \
             mock.patch.object(winclient_main, "update_region_display"), \
             mock.patch.object(winclient_main, "stop_singbox_core") as mock_stop, \
             mock.patch.object(winclient_main, "parse_and_write_config_async") as mock_parse, \
             mock.patch.object(winclient_main, "messagebox") as mock_mb, \
             mock.patch.object(winclient_main.threading, "Thread", _ImmediateThread):
            winclient_main.fetch_subscription("a" * 32, from_watchdog=True)
            mock_stop.assert_not_called()
            mock_mb.showwarning.assert_not_called()
            mock_parse.assert_called_once()

    def test_w4_sub_403_with_getuserinfo_network_error_triggers_expiration(self):
        fake_win = _SyncWindow()
        resp_403 = mock.MagicMock(status_code=403, text="Subscription expired")
        fake_sess = mock.MagicMock()
        fake_sess.__enter__.return_value = fake_sess
        fake_sess.get.return_value = resp_403

        with mock.patch.object(winclient_main, "window", fake_win), \
             mock.patch.object(winclient_main, "proxy_state", 1), \
             mock.patch.object(winclient_main, "_expired_notice_shown", False), \
             mock.patch.object(winclient_main, "create_direct_session", return_value=fake_sess), \
             mock.patch.object(winclient_main, "post_api_with_failover", side_effect=RuntimeError("net down")), \
             mock.patch.object(winclient_main, "stop_singbox_core") as mock_stop, \
             mock.patch.object(winclient_main, "messagebox") as mock_mb, \
             mock.patch.object(winclient_main.threading, "Thread", _ImmediateThread):
            winclient_main.fetch_subscription("a" * 32, from_watchdog=True)
            mock_stop.assert_called_once_with(kill_stray=True)
            mock_mb.showwarning.assert_called_once()
            self.assertEqual(winclient_main.proxy_state, 0)

    def test_n1_start_singbox_core_injects_tun_before_launch_on_uac_relaunch(self):
        outbound = {"type": "direct", "tag": "proxy"}
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_path = os.path.join(tmpdir, "config.json")
            fake_exe = os.path.join(tmpdir, "sing-box.exe")
            with open(fake_exe, "wb") as f:
                f.write(b"MZ")
            with mock.patch.dict(os.environ, {"WINDOWS_STORE_BUILD": "0"}):
                winclient_main.generate_singbox_config(outbound, use_tun=False, config_path=cfg_path)
                launched_inbounds = []

                def fake_launch(exe, path, timeout=15.0):
                    with open(path, "r", encoding="utf-8") as rf:
                        launched_inbounds.extend([ib["type"] for ib in json.load(rf)["inbounds"]])
                    return True, ""

                with mock.patch.object(winclient_main, "active_use_tun", True), \
                     mock.patch.object(winclient_main, "is_admin", return_value=True), \
                     mock.patch.object(winclient_main, "resource_path", return_value=fake_exe), \
                     mock.patch.object(winclient_main, "get_config_path", return_value=cfg_path), \
                     mock.patch.object(winclient_main, "stop_singbox_core"), \
                     mock.patch.object(winclient_main, "disable_win_system_proxy") as mock_disable_proxy, \
                     mock.patch.object(winclient_main, "_launch_singbox_once", side_effect=fake_launch):
                    self.assertTrue(winclient_main.start_singbox_core())
                self.assertEqual(launched_inbounds, ["tun", "mixed", "mixed"])
                mock_disable_proxy.assert_called_once()


if __name__ == "__main__":
    unittest.main()
