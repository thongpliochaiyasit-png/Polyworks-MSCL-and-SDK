using MahrGauge.Core;
using Xunit;

namespace MahrGauge.Core.Tests
{
    public class MeasureSequenceTests
    {
        [Fact]
        public void StepsThroughObjectsInOrder()
        {
            var s = new MeasureSequence();
            s.Start(new[] { "circle 4", " circle 5 ", "", "circle 6" });
            Assert.Equal(3, s.Objects.Count);
            Assert.Equal("circle 4", s.Current);
            s.Next();
            Assert.Equal("circle 5", s.Current);
            Assert.Equal("Next: circle 5  (2/3)", s.Describe());
            s.Back();
            Assert.Equal("circle 4", s.Current);
            s.Next(); s.Next(); s.Next();
            Assert.True(s.IsDone);
            Assert.Null(s.Current);
            s.Next();
            Assert.Equal(3, s.Index);
        }

        [Fact]
        public void DetectsSameList()
        {
            var s = new MeasureSequence();
            s.Start(new[] { "a", "b" });
            Assert.True(s.IsSameList(new[] { "a", " b" }));
            Assert.False(s.IsSameList(new[] { "b", "a" }));
            s.Stop();
            Assert.False(s.IsActive);
        }
    }
}

namespace MahrGauge.Core.Tests
{
    public class SerialTests
    {
        [Fact]
        public void ReadsValueAndSerialFromMarComTextFile()
        {
            GaugeReading r = MarComLineParser.Parse("5.76\t4294967295", System.DateTime.Now, 0);
            Assert.NotNull(r);
            Assert.Equal(5.76, r.Value, 6);
            Assert.Equal("4294967295", r.Serial);
            Assert.Equal("4294967295", r.WithSequence(3).Serial);
        }

        [Fact]
        public void PlainValueHasNoSerial()
        {
            GaugeReading r = MarComLineParser.Parse("7.49", System.DateTime.Now, 0);
            Assert.Equal(7.49, r.Value, 6);
            Assert.Null(r.Serial);
        }
    }
}
