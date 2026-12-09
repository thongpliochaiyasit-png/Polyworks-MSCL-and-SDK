using System;
using MahrGauge.Core;
using Xunit;

public class ParserTests
{
    [Theory]
    [InlineData("6.97", 6.97, LengthUnit.Unknown, null)]
    [InlineData("  +0006.970 mm\r", 6.97, LengthUnit.Millimeter, null)]
    [InlineData("01+0006.97", 6.97, LengthUnit.Unknown, 1)]
    [InlineData("01-0006.97 mm", -6.97, LengthUnit.Millimeter, 1)]
    [InlineData("01: -6,97 mm", -6.97, LengthUnit.Millimeter, 1)]
    [InlineData("A01 +6.970 in", 6.97, LengthUnit.Inch, 1)]
    [InlineData("3;12.5", 12.5, LengthUnit.Unknown, 3)]
    [InlineData("12 0.274\"", 0.274, LengthUnit.Inch, 12)]
    [InlineData("697", 697.0, LengthUnit.Unknown, null)]
    [InlineData("-0.005", -0.005, LengthUnit.Unknown, null)]
    [InlineData(".5", 0.5, LengthUnit.Unknown, null)]
    [InlineData("\u000201+0006.97\u0003", 6.97, LengthUnit.Unknown, 1)]
    public void Accepts(string line, double value, LengthUnit unit, int? channel)
    {
        Assert.True(MarComLineParser.TryParse(line, out double v, out LengthUnit u, out int? ch));
        Assert.Equal(value, v, 9);
        Assert.Equal(unit, u);
        Assert.Equal(channel, ch);
    }

    [Theory]
    [InlineData("")]
    [InlineData("   ")]
    [InlineData("Err 3")]
    [InlineData("----")]
    [InlineData("6.97 6.98 7.00")]
    [InlineData("OK")]
    [InlineData("6.97 cm")]
    public void Rejects(string line)
    {
        Assert.False(MarComLineParser.TryParse(line, out _, out _, out _));
    }

    [Fact]
    public void ConvertsInchToMillimeters()
    {
        var r = MarComLineParser.Parse("1.000 in", DateTime.Now);
        Assert.Equal(25.4, r.ToMillimeters(LengthUnit.Millimeter), 9);
        var r2 = MarComLineParser.Parse("2", DateTime.Now);
        Assert.Equal(50.8, r2.ToMillimeters(LengthUnit.Inch), 9);
        Assert.Equal(2.0, r2.ToMillimeters(LengthUnit.Millimeter), 9);
    }
}
