using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text;
using System.Windows.Forms;

namespace TeslaRootSSH;

internal static class PageConfig
{
    public static Control Build()
    {
        var root = new Panel { Dock = DockStyle.Fill, BackColor = Ui.Bg, AutoScroll = true };
        int y = 16;
        void Add(Control c) => root.Controls.Add(c);
        

        var h1 = Ui.H1("车机配置开关"); h1.Location = new Point(20, y); Add(h1); y += 36;
        var sub = Ui.Sub1("状态仅反映最近一次读取。未读取的配置请参考单独列出的默认值。"); sub.Location = new Point(20, y); Add(sub); y += 30;

        var search = new TextBox { Location = new Point(70, y), Width = 210 }; Add(new Label { Text = "搜索", AutoSize = true, ForeColor = Ui.Fg, Location = new Point(24, y + 4) }); Add(search);
        var kind = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Location = new Point(300, y), Width = 110 }; Add(kind);
        var mod = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Location = new Point(420, y), Width = 150 }; Add(mod);
        var onlyEdit = new CheckBox { Text = "只看可改", Checked = true, AutoSize = true, ForeColor = Ui.Fg, Location = new Point(585, y) }; Add(onlyEdit);
        var reload = Ui.Btn("重新读取", 90); reload.Location = new Point(690, y); Add(reload);
        y += 34;

        var status = Ui.Sub1("正在读取配置…"); status.Location = new Point(20, y); Add(status);
        var countLbl = Ui.Sub1(""); countLbl.Location = new Point(860, y); Add(countLbl); y += 24;

        var grid = new DataGridView
        {
            Location = new Point(20, y), Width = 1044, Height = 300,
            AllowUserToAddRows = false, ReadOnly = true,
            SelectionMode = DataGridViewSelectionMode.FullRowSelect, MultiSelect = false,
            AutoSizeColumnsMode = DataGridViewAutoSizeColumnsMode.Fill,
            BackgroundColor = Color.FromArgb(24, 24, 26), ForeColor = Ui.Fg,
            GridColor = Color.FromArgb(60, 60, 64), BorderStyle = BorderStyle.FixedSingle,
            RowHeadersVisible = false, EnableHeadersVisualStyles = false
        };
        grid.ColumnHeadersDefaultCellStyle.BackColor = Color.FromArgb(40, 40, 44);
        grid.ColumnHeadersDefaultCellStyle.ForeColor = Color.Gainsboro;
        grid.DefaultCellStyle.BackColor = Color.FromArgb(30, 31, 34);
        grid.DefaultCellStyle.ForeColor = Color.Gainsboro;
        grid.DefaultCellStyle.SelectionBackColor = Color.FromArgb(46, 120, 90);
        grid.Columns.Add("edit", "可改"); grid.Columns.Add("key", "原始键名"); grid.Columns.Add("cur", "当前值");
        grid.Columns.Add("desc", "中文说明"); grid.Columns.Add("mod", "模块");
        grid.Columns.Add("def", "默认值");
        grid.Columns["cur"]!.DefaultCellStyle.NullValue = "未读取";
        grid.Columns["def"]!.FillWeight = 55;
        grid.Columns[0].FillWeight = 30; grid.Columns[1].FillWeight = 190;
        grid.Columns[2].FillWeight = 55; grid.Columns[3].FillWeight = 220; grid.Columns[4].FillWeight = 70;
        Add(grid); y += 312;

        var detail = Ui.Sub1("选中上方任意一项，即可改开关 / 还原 / 导出。"); detail.Location = new Point(20, y); detail.MaximumSize = new Size(1044, 0); Add(detail); y += 30;
        var bTrue = Ui.Primary("✓ 已打开 (true)", 120); bTrue.Location = new Point(20, y); Add(bTrue);
        var bFalse = Ui.Btn("关闭 (false)", 120); bFalse.Location = new Point(150, y); Add(bFalse);
        var bRestore = Ui.Btn("还原此项初读值", 130); bRestore.Location = new Point(280, y); Add(bRestore);
        var bRestoreAll = Ui.Btn("一键还原初读值", 130); bRestoreAll.Location = new Point(420, y); Add(bRestoreAll);
        var bExport = Ui.Btn("导出当前表", 110); bExport.Location = new Point(560, y); Add(bExport);
        y += 40;
        var note = Ui.Sub1("改动前自动记录旧值，初读值保存在 backups；部分派生开关重启后可能自动恢复。"); note.Location = new Point(20, y); Add(note);

        var snapshot = LoadCatalog();
        var catalog = snapshot.Rows;
        DateTimeOffset? lastSuccess = snapshot.Received > 0 ? snapshot.CheckedAt : null;
        void UpdateStatus() => status.Text = snapshot.Status(DateTimeOffset.Now, lastSuccess);
        var ageTimer = new System.Windows.Forms.Timer { Interval = 5000 };
        ageTimer.Tick += (_, _) => UpdateStatus();
        root.Disposed += (_, _) => ageTimer.Dispose();
        ageTimer.Start();
        UpdateStatus();

        kind.Items.Add("全部大类"); foreach (var k in catalog.Select(r => r.kind).Distinct()) kind.Items.Add(k); kind.SelectedIndex = 0;
        mod.Items.Add("全部模块"); foreach (var m in catalog.Select(r => r.module).Distinct().OrderBy(x => x)) mod.Items.Add(m); mod.SelectedIndex = 0;

        void Refresh()
        {
            string q = search.Text.Trim().ToLower();
            var rows = catalog.Where(r =>
                (kind.SelectedIndex <= 0 || r.kind == (string)kind.SelectedItem!) &&
                (mod.SelectedIndex <= 0 || r.module == (string)mod.SelectedItem!) &&
                (q == "" || r.key.ToLower().Contains(q) || r.desc.Contains(q) || r.module.Contains(q)));
            grid.Rows.Clear();
            foreach (var r in rows)
            {
                // 车机没有这个键时当前值为空，按上游约定显示默认值并明确标注来源
                int idx = grid.Rows.Add("是", r.key,
                    r.current == null ? (r.LiveMissing ? BoolText(r.def) + " [默认]" : DBNull.Value) : BoolText(r.current),
                    r.LiveMissing ? r.desc + "（本构建无此键，显示默认值）" : r.desc, r.module, BoolText(r.def));
                grid.Rows[idx].Tag = r;
            }
            var missing = snapshot.LiveMissing;
            countLbl.Text = $"显示 {grid.Rows.Count}/{catalog.Count}" + (missing > 0 ? $"  本构建无 {missing}" : "");
        }
        search.TextChanged += (s, e) => Refresh();
        kind.SelectedIndexChanged += (s, e) => Refresh();
        mod.SelectedIndexChanged += (s, e) => Refresh();
        onlyEdit.CheckedChanged += (s, e) => Refresh();
        reload.Click += async (s, e) =>
        {
            var actions = new[] { reload, bTrue, bFalse, bRestore, bRestoreAll, bExport };
            foreach (var action in actions) action.Enabled = false;
            ageTimer.Stop();
            status.Text = "正在读取配置…";
            try
            {
                var next = await System.Threading.Tasks.Task.Run(LoadCatalog);
                if (root.IsDisposed) return;
                snapshot = next;
                catalog = next.Rows;
                if (next.Received > 0) lastSuccess = next.CheckedAt;
                Refresh();
                UpdateStatus();
            }
            finally
            {
                if (!root.IsDisposed)
                {
                    foreach (var action in actions) action.Enabled = true;
                    ageTimer.Start();
                }
            }
        };
        grid.SelectionChanged += (s, e) =>
        {
            if (grid.SelectedRows.Count > 0)
            {
                var r = grid.SelectedRows[0];
                detail.Text = $"{r.Cells[1].Value}   [{r.Cells[4].Value}]   {r.Cells[3].Value}";
                if (r.Tag is Row row && row.liveMissing)
                    detail.Text += "\r\n⚠️ 本构建的 ldvs 没有此键：当前显示的是 catalog 默认值，并非车机实测值，写入可能无效。";
            }
        };
        void WriteSel(string value)
        {
            if (grid.SelectedRows.Count == 0) { Msg("先选中一行"); return; }
            var key = grid.SelectedRows[0].Cells[1].Value?.ToString() ?? "";
            if (!ServiceMgr.PortUp(2200)) { Msg("隧道未连通：先在①页启动 SSH 通道"); return; }
            var (rc, o) = Backend.RunPython("car_config.py", $"--write \"{key}\" \"{value}\"");
            var good = rc == 0 && o.Contains("\"ok\": true");
            Msg(good ? $"{key} = {value} 写入成功（已回读校验）" : $"写入失败：{o.Trim()}");
            if (good) grid.SelectedRows[0].Cells[2].Value = BoolText(value);
        }

        bTrue.Click += (s, e) => WriteSel("true");
        bFalse.Click += (s, e) => WriteSel("false");
        bRestore.Click += (s, e) =>
        {
            if (grid.SelectedRows.Count == 0) { Msg("先选中一行"); return; }
            var key = grid.SelectedRows[0].Cells[1].Value?.ToString() ?? "";
            if (!ServiceMgr.PortUp(2200)) { Msg("隧道未连通：先在①页启动 SSH 通道"); return; }
            var (rc, o) = Backend.RunPython("car_config.py", $"--restore \"{key}\"");
            Msg(rc == 0 && o.Contains("\"ok\": true") ? $"已还原 {key} 初读值" : $"还原失败：{o.Trim()}");
            Refresh();
        };
        bRestoreAll.Click += (s, e) =>
        {
            if (!ServiceMgr.PortUp(2200)) { Msg("隧道未连通：先在①页启动 SSH 通道"); return; }
            if (MessageBox.Show("把所有已改动项还原为初读值？", "确认", MessageBoxButtons.OKCancel) != DialogResult.OK) return;
            var keys = catalog.Select(r => r.key).ToList();
            int ok = 0, bad = 0;
            foreach (var k in keys)
            {
                var (rc, o) = Backend.RunPython("car_config.py", $"--restore \"{k}\"");
                if (rc == 0 && o.Contains("\"ok\": true")) ok++; else bad++;
            }
            Msg($"还原完成：成功 {ok}，失败 {bad}");
            Refresh();
        };
        bExport.Click += (s, e) => Export(grid);
        Refresh();
        return root;
    }

    private static string BoolText(string v)
    {
        var l = (v ?? "").ToLower();
        if (l == "true" || l == "1") return "开 (true)";
        if (l == "false" || l == "0") return "关 (false)";
        return v ?? "";
    }
    private static void Msg(string t) => MessageBox.Show(t, "Tesla Root SSH", MessageBoxButtons.OK, MessageBoxIcon.Information);

    private static ConfigSnapshot LoadCatalog()
    {
        try
        {
            var (rc, output) = Backend.RunPython("car_config.py", "--dump");
            if (rc == 0) return ConfigSnapshot.Parse(output);
        }
        catch (Exception ex) when (ex is System.Text.Json.JsonException or FormatException
            or InvalidOperationException or KeyNotFoundException or IOException) { }
        return ConfigSnapshot.Offline(new[]
        {
            Path.Combine(Backend.ScriptsDir, "catalog.tsv"),
            Path.Combine(AppContext.BaseDirectory, "catalog.tsv"),
            "catalog.tsv",
            "/Users/zhaoyueyin/tesla-rootssh-win/catalog.tsv",
            "/Users/zhaoyueyin/tesla-rootssh-mac/catalog.tsv"
        });
    }

    private static void Export(DataGridView grid)
    {
        using var sfd = new SaveFileDialog { FileName = "车机配置表.csv", Filter = "CSV|*.csv" };
        if (sfd.ShowDialog() == DialogResult.OK)
        {
            using (var w = new StreamWriter(sfd.FileName, false, new UTF8Encoding(true)))
            {
                w.WriteLine(ConfigCsv.Line("可改", "原始键名", "当前值", "中文说明", "模块", "车机是否有此键"));
                foreach (DataGridViewRow row in grid.Rows)
                {
                    var r = row.Tag as ConfigRow;
                    string present = r?.LiveMissing == true ? "含默认值（本构建无此键）"
                        : (snapshot.State is "offline" or "failed" or "no_catalog" ? "-" : "是");
                    w.WriteLine(ConfigCsv.Line(Enumerable.Range(0, 5)
                        .Select(i => row.Cells[i].Value?.ToString()).Append(present).ToArray()));
                }
            }
            Msg("已导出：" + sfd.FileName);
        }
    }
}
