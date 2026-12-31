#!/usr/bin/env python3
"""300.12 LVM 触发链：AMD / Atom 两套芯片的 pe 调参与 CRC 重算。

Atom（Intel MCU2）的 lvm2 与 AMD 同一版本但堆布局不同，元数据里 4 个
stripe extent 必须调参（pe49/pe55/pe59/pe61；Atom 的一整套值已由 2026.26.300.12 真车验证）。这里锁住：
  - AMD 原厂 blob 不变（sha 2c04da17…）
  - Atom blob = AMD blob 改 4 个数 + 重算 mda_header 与 raw_locn 两处 CRC
  - 复算出的 Atom blob 只动文本里的 4 个数字与两处 CRC
"""
import hashlib
import os
import re
import struct
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAC_DIR = os.path.join(ROOT, "mac")
if MAC_DIR not in sys.path:
    sys.path.insert(0, MAC_DIR)

import lvm_usb as L  # noqa: E402

ATOM_SHA = "5ea143f9b3ea60c5cdd25c66beaa4e2100bbf46bb337037cbd25649452775e2e"


class TestLvmChip(unittest.TestCase):
    def test_amd_blob_untouched(self):
        b = L.blob_for_chip("amd")
        self.assertEqual(len(b), L.BLOB_BYTES)
        self.assertEqual(hashlib.sha256(b).hexdigest(), L.BLOB_SHA256)
        self.assertEqual(L.chip_of_blob(b), "amd")

    def test_atom_blob_only_changes_pe_and_crc(self):
        amd, atom = L.blob_for_chip("amd"), L.blob_for_chip("atom")
        self.assertEqual(len(atom), L.BLOB_BYTES)
        # LBA0 加载器与 LBA1 标签原样
        self.assertEqual(amd[:512], atom[:512])
        self.assertEqual(amd[512:4096], atom[512:4096])
        # 只允许动 mda_header（4 字节自身 crc + 4 字节 raw_locn crc）与文本里的 pe 数字
        t0, tlen = L._vg_text_span(amd)
        diffs = [i for i in range(L.BLOB_BYTES) if amd[i] != atom[i]]
        for i in diffs:
            self.assertTrue((4096 <= i < 4100) or (4152 <= i < 4156)
                            or (t0 <= i < t0 + tlen),
                            "unexpected diff at %d" % i)
        # pe 数字处只应该有 4 处数字变化（其余是 CRC 两处 4 字节）
        self.assertLessEqual(len(diffs), 16 + 12)

    def test_atom_pe_values_match_community(self):
        atom = L.blob_for_chip("atom")
        t0, tlen = L._vg_text_span(atom)
        text = atom[t0:t0 + tlen].decode("latin1")
        i = text.index("stripes = [")
        j = text.index("]", i)
        ents = re.findall(r'"(pv\d+)",\s*(\d+)', text[i:j])
        got = tuple(int(ents[k][1]) for k in L.PE59_SLOTS)
        # pe49 = 0x69c77 + 0x1a0 = 0x69e17 = 433687（真车验证 Atom 值）
        self.assertEqual(got[0], 0x69C77 + 0x1A0)
        self.assertEqual(got[0], 433687)
        self.assertEqual(got[1], 0xFFEE4F4)
        self.assertEqual(got[2], 0xFFB6204)
        self.assertEqual(got[3], 0xFE3CB29)
        self.assertEqual(got, L.PE_ATOM)
        # 其余 stripe 项与 AMD 相同
        for k, (pv, ext) in enumerate(ents):
            if k not in L.PE59_SLOTS:
                self.assertIn(ext, ("0", "1", "57408", "65520", "57240", "64640",
                                    "320319", "319975", "319967", "319959"))

    def test_atom_crcs_recomputed_and_valid(self):
        atom = L.blob_for_chip("atom")
        t0, tlen = L._vg_text_span(atom)
        text = atom[t0:t0 + tlen]
        self.assertEqual(struct.unpack_from("<I", atom, L.MDA_OFFSET + 56)[0], L._lvm_crc(text))
        mda = atom[L.MDA_OFFSET:L.MDA_OFFSET + L.MDA_HDR_BYTES]
        self.assertEqual(struct.unpack_from("<I", atom, L.MDA_OFFSET)[0], L._lvm_crc(mda[4:]))
        # 文本里 other fields 未动：seqno 还是 2
        self.assertIn(b"seqno = 2", text)

    def test_atom_sha_and_chip_detect(self):
        self.assertEqual(L.blob_sha256("atom"), ATOM_SHA)
        self.assertEqual(L.chip_of_blob(L.blob_for_chip("atom")), "atom")
        self.assertEqual(L.chip_of_blob(b"\0" * 10752), "")

    def test_build_image_uses_chip_blob(self):
        raw_a, ag = L.build_image("10.0.0.5", 2222, "amd")
        raw_t, _ = L.build_image("10.0.0.5", 2222, "atom")
        self.assertEqual(len(raw_a), L.IMG_SIZE)
        self.assertEqual(raw_a[:L.BLOB_BYTES], L.blob_for_chip("amd"))
        self.assertEqual(raw_t[:L.BLOB_BYTES], L.blob_for_chip("atom"))
        self.assertEqual(raw_a[L.AGENT_LBA * 512:L.AGENT_LBA * 512 + len(ag)], ag)
        self.assertIn(b'REV_HOSTS="10.0.0.5"', ag)
        with self.assertRaises(ValueError):
            L.build_image("10.0.0.5", 2222, "riscv")

    def test_retune_rejects_wrong_base_or_width(self):
        good = L.load_blob()
        with self.assertRaises(ValueError):
            L.retune_blob(good, (1, 2, 3, 4))          # 位数不同
        with self.assertRaises(ValueError):
            L.retune_blob(L.blob_for_chip("atom"), L.PE_ATOM)  # 非 AMD 原厂值
        with self.assertRaises(ValueError):
            L.retune_blob(good, (433687, 268362996))

    def test_parity_mac_win(self):
        for rel in ("lvm_usb.py", "lvm/B_66030_blob.bin", "lvm/ssh_agent.sh",
                    "lvm/sector_agent.sh"):
            with open(os.path.join(MAC_DIR, rel), "rb") as a, \
                    open(os.path.join(ROOT, "win", "scripts", rel), "rb") as b:
                self.assertEqual(a.read(), b.read(), "mismatch in " + rel)


class TestEsp32Gadget(unittest.TestCase):
    """ESP32-S3 gadget：两份 blob 头由 lvm_usb.py 生成，sketch 按 G_CHIP_ATOM 选一份。"""

    GADGET_DIR = os.path.join(ROOT, "esp32", "lvm_gadget")

    @staticmethod
    def _parse_header(text):
        body = text.split("{", 1)[1].rsplit("}", 1)[0]
        return bytes(int(x, 16) for x in re.findall(r"0x[0-9a-fA-F]{2}", body))

    def test_headers_match_generated_blobs(self):
        a = self._parse_header(L.esp32_header("amd"))
        t = self._parse_header(L.esp32_header("atom"))
        self.assertEqual(a, L.blob_for_chip("amd"))
        self.assertEqual(t, L.blob_for_chip("atom"))
        self.assertEqual(len(a), L.BLOB_BYTES)
        self.assertEqual(len(t), L.BLOB_BYTES)
        self.assertIn("USB_BLOB_AMD_LEN 10752u", L.esp32_header("amd"))
        self.assertIn("USB_BLOB_ATOM_LEN 10752u", L.esp32_header("atom"))
        self.assertIn(ATOM_SHA, L.esp32_header("atom"))

    def test_checked_in_headers_up_to_date(self):
        for chip in ("amd", "atom"):
            path = os.path.join(self.GADGET_DIR, "usb_blob_%s.h" % chip)
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), L.esp32_header(chip),
                                 "usb_blob_%s.h 过期：cd mac && python3 lvm_usb.py "
                                 "--emit-esp32-headers ../esp32/lvm_gadget" % chip)

    def test_sketch_uses_chip_selector_and_ran_marker(self):
        with open(os.path.join(self.GADGET_DIR, "lvm_gadget.ino"), encoding="utf-8") as f:
            s = f.read()
        self.assertIn("#define G_CHIP_ATOM 1", s)
        self.assertIn('#include "usb_blob_amd.h"', s)
        self.assertIn('#include "usb_blob_atom.h"', s)
        self.assertNotIn("usb_blob_cmd", s)          # 社区版写死的 AMD blob 已换成两份
        self.assertIn("RAN_LBA   = 131329", s)
        self.assertIn("g_ran_mark == (uint8_t)'L'", s)
        self.assertIn('\\"ran\\":%s', s)

    def test_ran_marker_constants(self):
        self.assertEqual(L.RAN_MARK_LBA * 512, 131329 * 512)
        self.assertEqual(L.RAN_MARK, ord("L"))


class TestSectorMailbox(unittest.TestCase):
    """扇区邮箱盘面（300.12 Atom 交接包真车验证的 f699e1e5…）：LBA 131072 = AGENT_SCRIPT 1777 B，
    LBA 131200 = 预埋命令，LBA 131264 输出、131328 状态、131329 'L'、131400..131448 调试标志。"""

    VERIFIED_IMG_SHA = "f699e1e53feee2485cab3c51e29decd8df52e02e3d9abf17a56ded08a7ae0355"

    def test_sector_agent_is_ino_script(self):
        """lvm/sector_agent.sh 与 esp32 sketch 内嵌的 AGENT_SCRIPT 逐字节一致（同一份 rapRabbit 脚本）。"""
        ag = L.load_sector_agent()
        self.assertEqual(len(ag), 1777)
        self.assertEqual(ag, L.load_sector_agent())
        ino = os.path.join(ROOT, "esp32", "lvm_gadget", "lvm_gadget.ino")
        with open(ino, encoding="utf-8") as f:
            src = f.read()
        s = src.index('R"AGENT(') + len('R"AGENT(')
        e = src.index(')AGENT"', s)
        self.assertEqual(ag, src[s:e].encode("utf-8"))

    def test_atom_sector_image_matches_verified_package(self):
        """Atom + sector + 默认命令 `id; uname -a` == 交接包真车已验证镜像 f699e1e5…（逐字节）。"""
        raw, ag = L.build_sector_image("", 2222, "atom")
        self.assertEqual(len(raw), L.IMG_SIZE)
        self.assertEqual(hashlib.sha256(raw).hexdigest(), self.VERIFIED_IMG_SHA)
        self.assertEqual(raw[:L.BLOB_BYTES], L.blob_for_chip("atom"))
        self.assertEqual(raw[L.AGENT_LBA * 512:L.AGENT_LBA * 512 + 1777], ag)
        # 其余全零（除了预埋命令扇区 131200）
        nz = [i for i in range(L.IMG_SIZE // 512) if any(raw[i * 512:(i + 1) * 512])]
        self.assertEqual(nz, [0, 1] + list(range(8, 21)) + [131072, 131073, 131074, 131075, 131200])
        self.assertTrue(raw[L.CMD_LBA * 512:].startswith(b"1\nid; uname -a"))

    def test_build_image_agent_mode_dispatch(self):
        raw_s, ag_s = L.build_image("10.0.0.5", 2222, "atom", "sector")
        self.assertEqual(ag_s, L.load_sector_agent())
        self.assertEqual(L.agent_kind(ag_s), "sector")
        raw_ssh, ag_ssh = L.build_image("10.0.0.5", 2222, "amd")
        self.assertEqual(L.agent_kind(ag_ssh), "ssh")
        self.assertIn(b'REV_HOSTS="10.0.0.5"', ag_ssh)
        with self.assertRaises(ValueError):
            L.build_image("10.0.0.5", 2222, "amd", "nope")
        # sector 模式下 hosts/port 不影响盘面（邮箱不需要网络）
        raw2, _ = L.build_image("9.9.9.9", 3333, "atom", "sector")
        self.assertEqual(raw_s, raw2)

    def test_trigger_cmd_fits_and_shrinks(self):
        c = L.trigger_cmd(["10.0.0.1"])
        self.assertIn("for H in 10.0.0.1; do curl", c)
        self.assertNotIn("/bin/sh -c", c)
        self.assertLessEqual(len(c.encode()), 510)
        many = ["10.%d.%d.%d" % (i, i, i) for i in range(40)]
        c2 = L.trigger_cmd(many)
        self.assertLessEqual(len(c2.encode()), 510)
        with self.assertRaises(ValueError):
            L.trigger_cmd([])

    def test_send_cmd_rejects_too_long(self):
        raw = bytearray(L.IMG_SIZE)
        with self.assertRaises(ValueError):
            L._put_cmd(raw, "x" * 600)
        L._put_cmd(raw, "id", 7)
        self.assertTrue(bytes(raw[L.CMD_LBA * 512:]).startswith(b"7\nid"))


class TestUiRouting(unittest.TestCase):
    """①页文案与下拉：mac / win 两边都写死 200.11 与 300.12 的分流，且 2b 有「代理」选 sector。"""

    def _read(self, rel):
        with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
            return f.read()

    def test_mac_ui_has_routing_and_agent(self):
        sw = self._read("mac/app/RootSSH/main.swift")
        self.assertIn("2. 200.11 及以下车机 · REMOVE_CMD 盘", sw)
        self.assertIn("2b. 300.12 车机 · LVM 触发盘", sw)
        self.assertIn("2026.26.200.11 及以下", sw)
        self.assertIn("2026.26.300.12", sw)
        self.assertIn('@Published var lvmAgent = "ssh"', sw)
        self.assertIn('["--agent", "sector"]', sw)
        self.assertIn('["--agent", "sector", "--trigger"]', sw)
        self.assertIn("扇区邮箱（预埋 id; uname -a，免网络）", sw)
        self.assertIn("root_confirmed", sw)
        self.assertNotIn("2. 专用 U 盘（只写末尾 N-2 扇区", sw)

    def test_win_ui_has_routing_and_agent(self):
        cs = self._read("win/PageHome.cs")
        self.assertIn("2. 200.11 及以下车机 · REMOVE_CMD 盘", cs)
        self.assertIn("2b. 300.12 车机 · LVM 触发盘", cs)
        self.assertIn("2026.26.200.11 及以下", cs)
        self.assertIn("扇区邮箱（预埋 id; uname -a，免网络）", cs)
        self.assertIn('--agent sector', cs)
        self.assertIn('--agent sector --trigger', cs)
        self.assertIn("lvmAgent.Items.Add", cs)
        self.assertNotIn("2. 专用 U 盘（只写末尾 N-2 扇区", cs)

    def test_win_inspect_reads_mailbox(self):
        cs = self._read("win/LvmDisk.cs")
        self.assertIn("skip=131200", cs)
        self.assertIn("131200L * 512", cs)
        self.assertIn("131264L * 512", cs)
        self.assertIn("131328L * 512", cs)
        self.assertIn("uid=0(root)", cs)
        self.assertIn("ROOT CONFIRMED", cs)

    def test_mac_disk_writer_geometry_three_paths(self):
        """「读不到设备几何信息（/dev/disk4）euid=0」：geometry 现在 ioctl 双节点 → IOKit → diskutil
        三条路 + errno 诊断，且写前先复核设备节点还在不在。"""
        sw = self._read("mac/app/RootSSH/DiskWriter.swift")
        self.assertIn("import IOKit", sw)
        self.assertIn("static func geometryDiag", sw)
        self.assertIn("IOBSDNameMatching", sw)
        self.assertIn("IORegistryEntryCreateCFProperty", sw)
        self.assertIn('"Size" as CFString', sw)
        self.assertIn('"BlockSize" as CFString', sw)
        self.assertIn("static func diskutilGeometry", sw)
        self.assertIn("static func geometryWithUnmount", sw)
        self.assertIn("static func geometryHint", sw)
        self.assertIn("geometryErrText", sw)
        self.assertIn("source: \"ioctl\"", sw)
        self.assertIn("source: \"iokit\"", sw)
        self.assertIn("source: \"diskutil\"", sw)
        # 原来的裸一句报错不能再出现（必须带诊断）
        self.assertNotIn('msg = "读不到设备几何信息（\(dev)）"; return done()', sw)
        msw = self._read("mac/app/RootSSH/main.swift")
        self.assertIn("--write-probe", msw)
        self.assertIn("geom_source", msw)
        self.assertIn("geom_err", msw)
        self.assertIn("geom_total", msw)
        # 提权前复核 selectedDisk 节点还在（盘号重新枚举）
        self.assertIn("FileManager.default.fileExists(atPath: selectedDisk)", msw)

    def test_readme_routes_and_atom_verified(self):
        md = self._read("README.md")
        self.assertIn("200.11 及以下 → REMOVE_CMD 盘；300.12 → LVM 触发盘", md)
        self.assertIn("f699e1e53feee2485cab3c51e29decd8df52e02e3d9abf17a56ded08a7ae0355", md)
        self.assertIn("0x6a040", md)
        self.assertIn("读不到设备几何信息", md)
        self.assertIn("iokit", md)
        self.assertIn("pe49 + 0x229", md)
        self.assertNotIn("F − 0x230` 顺着", md)


if __name__ == "__main__":
    unittest.main()
