using System;
using System.IO;
using System.Text;
using MahrGauge.Core;
using Xunit;

public class DelimitedAndSourcesTests
{
    private static readonly DateTime T = new DateTime(2026, 12, 9);

    [Theory]
    [InlineData("1;09.12.2026;12:00:01;2.73;mm", 2.73, LengthUnit.Millimeter)]
    [InlineData("12:00:01\t2,73", 2.73, LengthUnit.Unknown)]
    [InlineData("3;2,73", 2.73, LengthUnit.Unknown)]
    [InlineData("3,2.73", 2.73, LengthUnit.Unknown)]
    [InlineData("i-RF1;MarCal 16EWRi;-0.015 mm;OK", -0.015, LengthUnit.Millimeter)]
    [InlineData("\"5\";\"2.730\"", 2.73, LengthUnit.Unknown)]
    [InlineData("4;12", 12.0, LengthUnit.Unknown)]
    public void AutoPicksTheValueField(string line, double value, LengthUnit unit)
    {
        var r = MarComLineParser.Parse(line, T, 0);
        Assert.NotNull(r);
        Assert.Equal(value, r.Value, 9);
        Assert.Equal(unit, r.Unit);
    }

    [Fact]
    public void ExplicitColumn()
    {
        Assert.Equal(1.0, MarComLineParser.Parse("1;2.5;3.75", T, 1).Value);
        Assert.Equal(2.5, MarComLineParser.Parse("1;2.5;3.75", T, 2).Value);
        Assert.Null(MarComLineParser.Parse("1;abc;3.75", T, 2));
        Assert.Null(MarComLineParser.Parse("1;2.5", T, 5));
    }

    [Theory]
    [InlineData("09.12.2026;12:00:01")]
    [InlineData("Datum;Zeit;Wert")]
    [InlineData("Err;Err")]
    public void RejectsRowsWithoutValue(string line)
    {
        Assert.Null(MarComLineParser.Parse(line, T, 0));
    }

    [Fact]
    public void TextFileOverwrittenWithSameSizeReportsNewValue()
    {
        string path = Path.Combine(Path.GetTempPath(), "mahr_" + Guid.NewGuid().ToString("N") + ".txt");
        File.WriteAllText(path, "2.73\r\n");
        try
        {
            using var hub = new GaugeHub();
            var src = new TextFileGaugeSource(path, pollMs: 60000);
            hub.SetSource(src);
            hub.Connect();
            File.WriteAllText(path, "2.74\r\n");                    // same length, rewritten
            File.SetLastWriteTimeUtc(path, DateTime.UtcNow.AddSeconds(5));
            src.Poll();
            Assert.Equal(2.74, hub.Last.Value);
            File.WriteAllText(path, "Wert\r\n1;2.80\r\n2;2.81");    // rewritten, longer, last line unterminated
            File.SetLastWriteTimeUtc(path, DateTime.UtcNow.AddSeconds(10));
            src.Poll();
            Assert.Equal(2.81, hub.Last.Value);
            Assert.Equal(2, hub.Sequence);                            // only the last line of a rewrite counts
        }
        finally { File.Delete(path); }
    }

    [Fact]
    public void TextFileUtf16WithBom()
    {
        string path = Path.Combine(Path.GetTempPath(), "mahr_" + Guid.NewGuid().ToString("N") + ".txt");
        File.WriteAllText(path, "", Encoding.Unicode);
        try
        {
            using var hub = new GaugeHub();
            var src = new TextFileGaugeSource(path, pollMs: 60000);
            hub.SetSource(src);
            hub.Connect();
            File.WriteAllText(path, "1;2,73;mm\r\n", Encoding.Unicode);
            File.SetLastWriteTimeUtc(path, DateTime.UtcNow.AddSeconds(5));
            src.Poll();
            Assert.Equal(2.73, hub.Last.Value, 9);
            Assert.Equal(LengthUnit.Millimeter, hub.Last.Unit);
        }
        finally { File.Delete(path); }
    }

    [Fact]
    public void KeyboardSourcePushesOnlyWhenOpen()
    {
        using var hub = new GaugeHub();
        var kb = new KeyboardGaugeSource();
        hub.SetSource(kb);
        kb.Push("2.73");
        Assert.Null(hub.Last);
        hub.Connect();
        kb.Push(" 2,73 \r");
        Assert.Equal(2.73, hub.Last.Value, 9);
    }
}

public class TextFileUnterminatedTests
{
    [Fact]
    public void LastLineWithoutLineEndIsReportedOnceStable()
    {
        string path = Path.Combine(Path.GetTempPath(), "mahr_" + Guid.NewGuid().ToString("N") + ".txt");
        File.WriteAllText(path, "Value\r\n");
        try
        {
            using var hub = new GaugeHub();
            var src = new TextFileGaugeSource(path, pollMs: 60000);
            hub.SetSource(src);
            hub.Connect();
            File.AppendAllText(path, "2.73");
            src.Poll();
            Assert.Null(hub.Last);            // maybe still being written
            src.Poll();
            Assert.Equal(2.73, hub.Last.Value);
            src.Poll();
            Assert.Equal(1, hub.Sequence);    // not repeated
            File.AppendAllText(path, "\r\n2.74\r\n");
            src.Poll();
            Assert.Equal(2.74, hub.Last.Value);
            Assert.Equal(2, hub.Sequence);    // the late CR/LF did not repeat 2.73
        }
        finally { File.Delete(path); }
    }
}

public class RealMarComFileTests
{
    // Device1.txt written by MarCom Professional ("Transfer to: Text File"), MarCal 16EWRi, 4 DATA presses
    // on the user's PC (2026-12-09): one value per line, '.' decimal point, CR/LF, appended.
    [Fact]
    public void ReadsEachAppendedValueOfTheRealFile()
    {
        string path = Path.Combine(Path.GetTempPath(), "mahr_" + Guid.NewGuid().ToString("N") + ".txt");
        File.WriteAllText(path, "");
        try
        {
            using var hub = new GaugeHub();
            var values = new System.Collections.Generic.List<double>();
            hub.ReadingReceived += (s, r) => values.Add(r.ToMillimeters(LengthUnit.Millimeter));
            var src = new TextFileGaugeSource(path, pollMs: 60000);
            hub.SetSource(src);
            hub.Connect();
            foreach (string v in new[] { "9.92", "8.48", "11.38", "10.37" })
            {
                File.AppendAllText(path, v + "\r\n");
                src.Poll();
            }
            src.Poll();
            Assert.Equal(new[] { 9.92, 8.48, 11.38, 10.37 }, values);
        }
        finally { File.Delete(path); }
    }
}
