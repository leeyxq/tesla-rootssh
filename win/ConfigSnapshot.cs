using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;

namespace TeslaRootSSH;

// Only consumes the most recent desktop read. Timers never contact the vehicle.
internal sealed record ConfigRow(string key, string kind, string module, string desc,
                                 string def, string? current, bool LiveMissing = false);

internal sealed record ConfigSnapshot(List<ConfigRow> Rows, string State, DateTimeOffset CheckedAt)
{
    public int Received { get; } = Rows.Count(row => row.current != null);
    // 车机 ldvs 中不存在的键：当前值回落为 catalog 默认值，必须与实测值区分显示。
    public int LiveMissing { get; } = Rows.Count(row => row.LiveMissing);

    public static ConfigSnapshot Parse(string json)
    {
        using var doc = JsonDocument.Parse(json);
        var root = doc.RootElement;
        string state = root.GetProperty("state").GetString() ?? "failed";
        var checkedAt = root.GetProperty("checked_at").GetDateTimeOffset();
        bool measured = state is "partial" or "complete";
        var rows = new List<ConfigRow>();
        foreach (var item in root.GetProperty("items").EnumerateArray())
        {
            string Field(string name) => item.GetProperty(name).GetString() ?? "";
            var value = Field("current");
            bool liveMissing = item.TryGetProperty("live_missing", out var lm) && lm.ValueKind == JsonValueKind.True;
            rows.Add(new ConfigRow(Field("key"), Field("kind"), Field("module"),
                Field("desc"), Field("default"), measured && value.Length > 0 && !liveMissing ? value : null,
                liveMissing));
        }
        return new ConfigSnapshot(rows, state, checkedAt);
    }

    public static ConfigSnapshot Offline(string[] candidates)
    {
        foreach (var file in candidates)
        {
            if (!File.Exists(file)) continue;
            var rows = new List<ConfigRow>();
            try
            {
                foreach (var line in File.ReadLines(file))
                {
                    var fields = line.Split('\t');
                    if (fields.Length < 4 || string.IsNullOrWhiteSpace(fields[0])) continue;
                    rows.Add(new ConfigRow(fields[0], fields[1], fields[2], fields[3],
                        fields.Length > 4 ? fields[4] : "", null));
                }
            }
            catch (Exception ex) when (ex is IOException or UnauthorizedAccessException) { continue; }
            if (rows.Count > 0) return new ConfigSnapshot(rows, "failed", DateTimeOffset.Now);
        }
        return new ConfigSnapshot(new List<ConfigRow>(), "no_catalog", DateTimeOffset.Now);
    }

    public string Status(DateTimeOffset now, DateTimeOffset? lastSuccess)
    {
        var label = State switch
        {
            "complete" => "读取完整",
            "partial" => "部分读取",
            "offline" => "离线",
            "no_catalog" => "配置表不可用",
            _ => "读取失败"
        };
        var last = lastSuccess?.ToLocalTime().ToString("HH:mm:ss") ?? "暂无";
        var stale = Received > 0 && (now - CheckedAt).TotalSeconds >= 60 ? "  ·  快照已过期，请重新读取" : "";
        var missing = LiveMissing > 0 ? $"  ·  本构建无 {LiveMissing} 项（显示默认值）" : "";
        return $"{label}  ·  实读 {Received}/{Rows.Count}  ·  未读取 {Rows.Count - Received}{missing}  ·  最近成功 {last}{stale}";
    }
}

internal static class ConfigCsv
{
    // Preserve the five existing columns, including any embedded line breaks.
    internal static string Line(params string?[] values) =>
        string.Join(",", values.Select(value => "\"" + (value ?? "").Replace("\"", "\"\"") + "\""));
}
