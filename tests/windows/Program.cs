using Microsoft.VisualBasic.FileIO;
using TeslaRootSSH;

static void Check(bool condition, string name)
{
    if (!condition) throw new InvalidDataException(name);
}

var file = Path.Combine(AppContext.BaseDirectory, "catalog.tsv");
var fallback = ConfigSnapshot.Offline(new[] { file });
Check(fallback.Rows.Count > 0 && fallback.Received == 0, "fallback");
var records = fallback.Rows.Select(row => new[] { "是", row.key, row.def, row.desc, row.module }).ToList();
records.Add(new[] { "是", "special", "", "中文,\"引号\"\n下一行", " " });
using var buffer = new StringWriter();
foreach (var row in records) buffer.WriteLine(ConfigCsv.Line(row));
using var reader = new TextFieldParser(new StringReader(buffer.ToString()));
reader.SetDelimiters(",");
reader.TrimWhiteSpace = false;
reader.HasFieldsEnclosedInQuotes = true;
foreach (var expected in records)
    Check(reader.ReadFields()?.SequenceEqual(expected) == true, "CSV round trip");
Check(reader.EndOfData, "unexpected rows");
Check(ConfigCsv.Line(null, "0") == "\"\",\"0\"", "unread field");

const string fixture = """
{"checked_at":"2026-01-01T08:00:00+08:00","state":"partial","items":[
    {"key":"a","kind":"k","module":"m","desc":"d","default":"1","current":"0"},
    {"key":"b","kind":"k","module":"m","desc":"d","default":"0","current":""}]}
""";
var snapshot = ConfigSnapshot.Parse(fixture);
var now = snapshot.CheckedAt;
Check(snapshot.Received == 1 && snapshot.Rows[0].current == "0", "partial read");
Check(snapshot.Rows[1].current == null && snapshot.Rows[1].def == "0", "default separation");
Check(!snapshot.Status(now.AddSeconds(59), now).Contains("过期"), "fresh");
Check(snapshot.Status(now.AddSeconds(60), now).Contains("过期"), "stale");
Check(ConfigSnapshot.Parse(fixture.Replace("partial", "offline")).Received == 0, "offline");
Console.WriteLine($"Passed snapshot checks and {records.Count} CSV records");
