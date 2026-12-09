using System;
using System.IO;
using System.Threading;
using System.Threading.Tasks;
using MahrGauge.Core;
using Xunit;

public class HubTests
{
    [Fact]
    public void KeepsLastAndCountsReadings()
    {
        using var hub = new GaugeHub();
        Assert.Null(hub.PushLine("Err"));
        var r1 = hub.PushLine("6.97");
        var r2 = hub.PushLine("01+0007.01");
        Assert.Equal(1, r1.Sequence);
        Assert.Equal(2, r2.Sequence);
        Assert.Same(r2, hub.Last);
    }

    [Fact]
    public void ChannelFilterSkipsOtherChannelsButKeepsLinesWithoutChannel()
    {
        using var hub = new GaugeHub { ChannelFilter = 2 };
        Assert.Null(hub.PushLine("01+0001.00"));
        Assert.NotNull(hub.PushLine("02+0002.00"));
        Assert.NotNull(hub.PushLine("3.00"));
        Assert.Equal(3.0, hub.Last.Value);
    }

    [Fact]
    public async Task WaitForNextReturnsOnlyNewerReading()
    {
        using var hub = new GaugeHub();
        hub.PushLine("1.0");
        long after = hub.Sequence;
        var t = Task.Run(() => hub.WaitForNext(after, TimeSpan.FromSeconds(5)));
        Thread.Sleep(100);
        Assert.False(t.IsCompleted);
        hub.PushLine("2.0");
        var done = await Task.WhenAny(t, Task.Delay(2000));
        Assert.Same(t, done);
        Assert.Equal(2.0, (await t).Value);
    }

    [Fact]
    public void WaitForNextTimesOutAndHonoursCancel()
    {
        using var hub = new GaugeHub();
        Assert.Null(hub.WaitForNext(0, TimeSpan.FromMilliseconds(80)));
        int pumps = 0;
        Assert.Null(hub.WaitForNext(0, TimeSpan.FromSeconds(10), () => pumps++, () => pumps >= 3));
        Assert.True(pumps >= 3);
    }

    [Fact]
    public void SimulatedSourceFeedsHub()
    {
        using var hub = new GaugeHub();
        var sim = new SimulatedGaugeSource(nominal: 10.0, noise: 0.01);
        hub.SetSource(sim);
        sim.RequestValue();                 // closed: nothing
        Assert.Null(hub.Last);
        hub.Connect();
        sim.RequestValue();
        Assert.NotNull(hub.Last);
        Assert.Equal(1, hub.Last.Channel);
        Assert.InRange(hub.Last.Value, 9.99, 10.01);
        Assert.Equal(LengthUnit.Millimeter, hub.Last.Unit);
    }

    [Fact]
    public void TextFileSourceReportsOnlyAppendedLines()
    {
        string path = Path.Combine(Path.GetTempPath(), "mahr_" + Guid.NewGuid().ToString("N") + ".txt");
        File.WriteAllText(path, "1.11\r\n");
        try
        {
            using var hub = new GaugeHub();
            var src = new TextFileGaugeSource(path, pollMs: 60000);
            hub.SetSource(src);
            hub.Connect();
            src.Poll();
            Assert.Null(hub.Last);          // old content ignored
            File.AppendAllText(path, "2.22\r\n3.3");
            src.Poll();
            Assert.Equal(2.22, hub.Last.Value);
            File.AppendAllText(path, "3\r\n");
            src.Poll();
            Assert.Equal(3.33, hub.Last.Value);
            File.WriteAllText(path, "4.44\n");   // truncated + rewritten
            src.Poll();
            Assert.Equal(4.44, hub.Last.Value);
        }
        finally { File.Delete(path); }
    }
}
