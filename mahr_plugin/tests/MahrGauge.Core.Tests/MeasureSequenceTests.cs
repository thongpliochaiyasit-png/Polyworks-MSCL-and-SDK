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
