using MahrGauge.Core;
using Xunit;

public class LineAssemblerTests
{
    [Fact]
    public void SplitsOnAnyLineEndAcrossChunks()
    {
        var a = new LineAssembler();
        Assert.Empty(a.Push("01+00"));
        Assert.Equal(new[] { "01+0006.97" }, a.Push("06.97\r"));
        Assert.Equal(new[] { "6.98", "7.00" }, a.Push("\n6.98\n7.00\r\n"));
        Assert.Equal(string.Empty, a.Pending);
    }

    [Fact]
    public void DropsRunawayGarbage()
    {
        var a = new LineAssembler(maxLength: 8);
        Assert.Empty(a.Push("0123456789ABCDEF"));
        Assert.Equal(new[] { "6.97" }, a.Push("\r6.97\r"));
    }
}
