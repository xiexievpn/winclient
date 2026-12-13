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

        with open(os.path.join(WINCLIENT_DIR, "installer.iss"), "r", encoding="utf-8") as f:
            iss_src = f.read()
        self.assertIn("OutputBaseFilename=xiexievpn", iss_src)

        with open(os.path.join(WINCLIENT_DIR, ".github", "workflows", "build-windows.yml"), "r", encoding="utf-8") as f:
            wf_src = f.read()
        self.assertIn("name: xiexievpn-windows", wf_src)
        self.assertIn("release-artifacts/xiexievpn.exe", wf_src)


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

        def shell_ok(*args):
            events.append(("shell_exec", winclient_main.mutex))
            return 42

        fake_windll.shell32.ShellExecuteW.side_effect = shell_ok

        # 1. Success path: mutex released strictly BEFORE ShellExecuteW, not re-acquired.
        with mock.patch.dict(os.environ, {"WINDOWS_STORE_BUILD": "0"}), \
             mock.patch.object(winclient_main.sys, "platform", "win32"), \
             mock.patch.object(winclient_main, "win32api", fake_win32api), \
             mock.patch.object(winclient_main, "win32event", fake_win32event), \
             mock.patch.object(winclient_main, "cleanup_proxy_silent"), \
             mock.patch.object(winclient_main.ctypes, "windll", fake_windll, create=True):
            winclient_main.mutex = "ORIG_HANDLE"
            self.assertTrue(winclient_main.request_tun_elevation())
            self.assertIsNone(winclient_main.mutex)
            self.assertEqual(events, [("close", "ORIG_HANDLE"), ("shell_exec", None)])

        # 2. UAC cancelled (rc <= 32): mutex released before ShellExecuteW, then re-acquired.
        events.clear()
        fake_windll.shell32.ShellExecuteW.side_effect = lambda *args: (
            events.append(("shell_exec", winclient_main.mutex)) or 5
        )
        with mock.patch.dict(os.environ, {"WINDOWS_STORE_BUILD": "0"}), \
             mock.patch.object(winclient_main.sys, "platform", "win32"), \
             mock.patch.object(winclient_main, "win32api", fake_win32api), \
             mock.patch.object(winclient_main, "win32event", fake_win32event), \
             mock.patch.object(winclient_main, "cleanup_proxy_silent"), \
             mock.patch.object(winclient_main.ctypes, "windll", fake_windll, create=True):
            winclient_main.mutex = "ORIG_HANDLE_2"
            self.assertFalse(winclient_main.request_tun_elevation())
            self.assertEqual(winclient_main.mutex, "REACQUIRED_HANDLE")
            self.assertEqual(
                events,
                [
                    ("close", "ORIG_HANDLE_2"),
                    ("shell_exec", None),
                    ("create", winclient_main.SINGLE_INSTANCE_MUTEX_NAME),
                ],
            )

        # 3. ShellExecuteW exception: mutex re-acquired and returns False.
        events.clear()
        def shell_boom(*args):
            events.append(("shell_exec", winclient_main.mutex))
            raise OSError("UAC error")

        fake_windll.shell32.ShellExecuteW.side_effect = shell_boom
        with mock.patch.dict(os.environ, {"WINDOWS_STORE_BUILD": "0"}), \
             mock.patch.object(winclient_main.sys, "platform", "win32"), \
             mock.patch.object(winclient_main, "win32api", fake_win32api), \
             mock.patch.object(winclient_main, "win32event", fake_win32event), \
             mock.patch.object(winclient_main, "cleanup_proxy_silent"), \
             mock.patch.object(winclient_main.ctypes, "windll", fake_windll, create=True):
            winclient_main.mutex = "ORIG_HANDLE_3"
            self.assertFalse(winclient_main.request_tun_elevation())
            self.assertEqual(winclient_main.mutex, "REACQUIRED_HANDLE")
            self.assertEqual(
                events,
                [
                    ("close", "ORIG_HANDLE_3"),
                    ("shell_exec", None),
                    ("create", winclient_main.SINGLE_INSTANCE_MUTEX_NAME),
                ],
            )
            winclient_main.mutex = None


if __name__ == "__main__":
    unittest.main()
