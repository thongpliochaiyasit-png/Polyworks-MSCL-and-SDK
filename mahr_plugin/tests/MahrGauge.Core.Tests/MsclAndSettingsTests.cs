using System;
using System.IO;
using MahrGauge.Core;
using Xunit;

public class MsclAndSettingsTests
{
    [Fact]
    public void BuildsControlMeasured()
    {
        Assert.Equal("MEASURE CONTROL MEASURED ( { \"Numerical Value\" }, 6.97 )",
            Mscl.ControlMeasured(new[] { "Numerical Value" }, 6.97));
        Assert.Equal("MEASURE CONTROL MEASURED ( { \"Length\" }, -0.125, { \"CM 1\", \"CM 2\" } )",
            Mscl.ControlMeasured(new[] { "Length" }, -0.125, new[] { "CM 1", "", "CM 2" }));
    }

    [Fact]
    public void RefusesUnsafeInput()
    {
        Assert.Throws<ArgumentException>(() => Mscl.Quote("a\"b"));
        Assert.Throws<ArgumentException>(() => Mscl.Number(double.NaN));
        Assert.Throws<ArgumentException>(() => Mscl.ControlMeasured(new string[0], 1));
    }

    [Fact]
    public void SplitsNames()
    {
        Assert.Equal(new[] { "A", "B c", "D" }, Mscl.SplitNames(" A; B c ,D;;"));
    }

    [Fact]
    public void SettingsRoundTrip()
    {
        string path = Path.Combine(Path.GetTempPath(), "mahr_" + Guid.NewGuid().ToString("N"), "settings.ini");
        var s = new PluginSettings
        {
            Source = SourceKind.TextFile, PortName = "COM7", BaudRate = 4800, RequestString = "?\\r",
            TextFilePath = @"C:\MarCom\out.txt", DeviceUnits = LengthUnit.Inch, ChannelFilter = 2,
            TimeoutMs = 1234, TextColumn = 4, DefaultControl = "Numerical Value", AutoConnect = false, AutoApplyToSelection = true,
            SimulatedNominal = 12.5,
        };
        s.Save(path);
        var t = PluginSettings.Load(path);
        Assert.Equal(SourceKind.TextFile, t.Source);
        Assert.Equal("COM7", t.PortName);
        Assert.Equal(4800, t.BaudRate);
        Assert.Equal("?\r", PluginSettings.Unescape(t.RequestString));
        Assert.Equal(@"C:\MarCom\out.txt", t.TextFilePath);
        Assert.Equal(LengthUnit.Inch, t.DeviceUnits);
        Assert.Equal(2, t.ChannelFilter);
        Assert.Equal(1234, t.TimeoutMs);
        Assert.Equal(4, t.TextColumn);
        Assert.Equal("Numerical Value", t.DefaultControl);
        Assert.False(t.AutoConnect);
        Assert.True(t.AutoApplyToSelection);
        Assert.Equal(12.5, t.SimulatedNominal);
        Directory.Delete(Path.GetDirectoryName(path), true);
    }

    [Fact]
    public void MissingFileGivesDefaults()
    {
        var s = PluginSettings.Load(Path.Combine(Path.GetTempPath(), "nope_" + Guid.NewGuid().ToString("N") + ".ini"));
        Assert.Equal(SourceKind.TextFile, s.Source);
        Assert.Equal(9600, s.BaudRate);
    }
}
